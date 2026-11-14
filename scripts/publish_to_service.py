#!/usr/bin/env python3
"""Deploy the report to the Power BI service from any machine, with no Power BI Desktop step.

Power BI Desktop runs on Windows only. This script sends the generated semantic model (TMDL)
and report (PBIR) straight to a workspace through the Fabric REST API, then uses the Power BI
REST API to refresh it, check its totals against the Python copy of the cleaning, and set the
refresh schedule. Sign-in comes from the Azure CLI (`az login`); no secret is stored anywhere.

Steps, run in order (each can be run on its own):
  deploy     build the project for your SharePoint site and create or update both items
  refresh    run a refresh and wait for it (needs the data source signed in once, see below)
  verify     query the refreshed model and compare every month and program with the Python copy
  schedule   turn on the refresh schedule from config/publish.json

Usage:
  az login --allow-no-subscriptions
  python3 scripts/publish_to_service.py --workspace "Sample Reports" \\
      --site-url https://contoso.sharepoint.com/sites/Reports --folder-name "Shared Documents/Monthly Report Autopilot Sample" \\
      --steps deploy refresh verify schedule

Publish to web has no API. After verify passes, the last step is one click in the service:
File > Embed report > Publish to web (public). See docs/publish-runbook.md.
"""

from __future__ import annotations

import argparse
import base64
import json
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

import build_pbip
from clean_exports import clean_folder
from report import month_start
from rules import ROOT

FABRIC = "https://api.fabric.microsoft.com/v1"
POWERBI = "https://api.powerbi.com/v1.0/myorg"
STATE_PATH = ROOT / "config" / "deployed.json"
MODEL_NAME = "Monthly Report Autopilot"
CREDENTIALS_CLICK = ("In the Power BI service open the workspace, then the semantic model's ... menu > Settings > "
                     "Data source credentials > Edit credentials > Authentication method OAuth2 > Sign in. "
                     "Then run this step again.")


def tls_context() -> ssl.SSLContext:
    """Use certifi's certificate bundle when it is installed. The python.org build of Python on macOS
    ships without system certificates until its Install Certificates step is run."""
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


TLS = tls_context()


class ServiceError(RuntimeError):
    """A Fabric or Power BI API call failed. The message names the call and the service's answer."""


# ---------------------------------------------------------------- sign-in and HTTP

def token(resource: str) -> str:
    try:
        result = subprocess.run(["az", "account", "get-access-token", "--resource", resource, "--query", "accessToken",
                                 "-o", "tsv"], capture_output=True, text=True, check=True)
    except FileNotFoundError as error:
        raise ServiceError("The Azure CLI (az) is not installed. Install it, then run: az login --allow-no-subscriptions") from error
    except subprocess.CalledProcessError as error:
        raise ServiceError("Not signed in. Run: az login --allow-no-subscriptions\n" + error.stderr.strip()) from error
    return result.stdout.strip()


def call(method: str, url: str, bearer: str, body: dict | None = None) -> tuple[int, dict, dict]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {bearer}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=120, context=TLS) as response:
            raw = response.read()
            return response.status, dict(response.headers), json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise ServiceError(f"{method} {url} returned {error.code}: {detail}") from error


def wait_for_operation(headers: dict, bearer: str, what: str) -> dict:
    """Fabric create and update calls may return 202 with an operation to poll."""
    operation = headers.get("x-ms-operation-id") or headers.get("X-Ms-Operation-Id")
    if not operation:
        return {}
    for _ in range(60):
        _, _, state = call("GET", f"{FABRIC}/operations/{operation}", bearer)
        if state.get("status") == "Succeeded":
            try:
                return call("GET", f"{FABRIC}/operations/{operation}/result", bearer)[2]
            except ServiceError:
                return {}
        if state.get("status") == "Failed":
            raise ServiceError(f"{what} failed: {json.dumps(state.get('error', state))}")
        time.sleep(3)
    raise ServiceError(f"{what} did not finish within three minutes")


# ---------------------------------------------------------------- deploy

def parts(folder: Path, skip: set[str] = frozenset()) -> list[dict]:
    found = []
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).as_posix()
        if path.is_file() and relative not in skip and not relative.startswith(".pbi/"):
            found.append({"path": relative, "payload": base64.b64encode(path.read_bytes()).decode(), "payloadType": "InlineBase64"})
    return found


def report_pbir(model_id: str) -> dict:
    """A report in the service points at its model by id, not by a relative folder path."""
    return {"version": "4.0", "datasetReference": {"byConnection": {
        "connectionString": None, "pbiServiceModelId": None, "pbiModelVirtualServerName": "sobe_wowvirtualserver",
        "pbiModelDatabaseName": model_id, "name": "EntityDataSource", "connectionType": "pbiServiceXmlaStyleLive"}}}


def list_all(url: str, bearer: str) -> list[dict]:
    """Follow Fabric's continuationUri until every page is read."""
    items: list[dict] = []
    while url:
        _, _, page = call("GET", url, bearer)
        items += page.get("value", [])
        url = page.get("continuationUri")
    return items


def find_workspace(name: str, bearer: str) -> dict:
    matches = [w for w in list_all(f"{FABRIC}/workspaces", bearer) if w["displayName"].lower() == name.lower()]
    if not matches:
        raise ServiceError(f"No workspace named '{name}'. In the Power BI service: Workspaces > + New workspace, "
                           "name it, then run this again.")
    return matches[0]


def upsert(kind: str, workspace_id: str, name: str, definition: dict, bearer: str) -> str:
    existing = [i for i in list_all(f"{FABRIC}/workspaces/{workspace_id}/{kind}", bearer) if i["displayName"] == name]
    if existing:
        item_id = existing[0]["id"]
        _, headers, _ = call("POST", f"{FABRIC}/workspaces/{workspace_id}/{kind}/{item_id}/updateDefinition",
                             bearer, {"definition": definition})
        wait_for_operation(headers, bearer, f"Updating {name}")
        return item_id
    _, headers, created = call("POST", f"{FABRIC}/workspaces/{workspace_id}/{kind}", bearer,
                               {"displayName": name, "definition": definition})
    result = wait_for_operation(headers, bearer, f"Creating {name}") or created
    if "id" in result:
        return result["id"]
    return next(i["id"] for i in list_all(f"{FABRIC}/workspaces/{workspace_id}/{kind}", bearer) if i["displayName"] == name)


def deploy(args: argparse.Namespace) -> dict:
    bearer = token("https://api.fabric.microsoft.com")
    workspace = find_workspace(args.workspace, bearer)
    _, _, details = call("GET", f"{FABRIC}/workspaces/{workspace['id']}", bearer)
    if not details.get("capacityId"):
        print("Note: this workspace has no Fabric capacity assigned. If the create below fails with a capacity "
              "error, start the free Fabric trial (profile picture > Free trial) and assign it to the workspace "
              "(workspace Settings > License info > Edit > Trial).")
    with tempfile.TemporaryDirectory() as tmp:
        project = build_pbip.build(Path(tmp), "sharepoint", args.site_url, args.folder_name, pq_out=Path(tmp) / "pq")
        model_dir = project / f"{build_pbip.PROJECT}.SemanticModel"
        report_dir = project / f"{build_pbip.PROJECT}.Report"
        model_id = upsert("semanticModels", workspace["id"], MODEL_NAME, {"format": "TMDL", "parts": parts(model_dir)}, bearer)
        print(f"Semantic model ready: {model_id}")
        report_parts = parts(report_dir, skip={"definition.pbir"})
        report_parts.append({"path": "definition.pbir", "payloadType": "InlineBase64",
                             "payload": base64.b64encode(json.dumps(report_pbir(model_id)).encode()).decode()})
        report_id = upsert("reports", workspace["id"], MODEL_NAME, {"format": "PBIR", "parts": report_parts}, bearer)
        print(f"Report ready: {report_id}")
    state = {"workspace_id": workspace["id"], "workspace_name": workspace["displayName"],
             "semantic_model_id": model_id, "report_id": report_id,
             "report_url": f"https://app.powerbi.com/groups/{workspace['id']}/reports/{report_id}"}
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"Open it: {state['report_url']}")
    return state


# ---------------------------------------------------------------- refresh, verify, schedule

def load_state() -> dict:
    if not STATE_PATH.exists():
        raise ServiceError("Run the deploy step first; config/deployed.json is missing.")
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def refresh(_args: argparse.Namespace) -> None:
    state, bearer = load_state(), token("https://analysis.windows.net/powerbi/api")
    base = f"{POWERBI}/groups/{state['workspace_id']}/datasets/{state['semantic_model_id']}"
    try:
        call("POST", f"{base}/refreshes", bearer, {"notifyOption": "NoNotification"})
    except ServiceError as error:
        if "credential" in str(error).lower() or "DMTS" in str(error):
            raise ServiceError(f"The data source is not signed in yet. {CREDENTIALS_CLICK}") from error
        raise
    for _ in range(80):
        time.sleep(15)
        _, _, history = call("GET", f"{base}/refreshes?$top=1", bearer)
        latest = history["value"][0]
        if latest["status"] == "Completed":
            print("Refresh completed.")
            return
        if latest["status"] in ("Failed", "Disabled", "Cancelled"):
            detail = latest.get("serviceExceptionJson", "")
            hint = f" {CREDENTIALS_CLICK}" if "credential" in detail.lower() else ""
            raise ServiceError(f"Refresh {latest['status']}: {detail}{hint}")
    raise ServiceError("Refresh still running after 20 minutes. Check the semantic model's refresh history.")


# executeQueries returns one result table per request, so the two checks are two requests.
VERIFY_FIGURES_DAX = """EVALUATE
SUMMARIZECOLUMNS (
    DimDate[MonthStart], DimProgram[program_id],
    "Households", [Households Served], "Services", [Services Delivered],
    "NewHouseholds", [New Households], "Units", [Units Delivered]
)"""
VERIFY_TOTALS_DAX = """EVALUATE ROW ( "Kept", [Rows Kept], "Duplicates", [Duplicates Set Aside], "Files", [Files Loaded], "Tied", SUM ( LoadAudit[ties] ) )"""


def run_dax(url: str, bearer: str, query: str) -> list[dict]:
    _, _, answer = call("POST", url, bearer, {"queries": [{"query": query}], "serializerSettings": {"includeNulls": True}})
    return answer["results"][0]["tables"][0]["rows"]


def expected_figures() -> tuple[dict, dict]:
    rows, audits = clean_folder()
    groups: dict[tuple[str, str], list] = defaultdict(list)
    for r in rows:
        groups[(month_start(r.service_date).isoformat(), r.program_id)].append(r)
    by_key = {k: {"Households": len({r.household_id for r in v}), "Services": len(v),
                  "NewHouseholds": len({r.household_id for r in v if r.first_visit}),
                  "Units": round(sum(r.units or 0 for r in v), 2)} for k, v in groups.items()}
    totals = {"Kept": len(rows), "Duplicates": sum(a.duplicate_rows for a in audits), "Files": len(audits),
              "Tied": sum(1 for a in audits if a.ties)}
    return by_key, totals


def verify(_args: argparse.Namespace) -> None:
    state, bearer = load_state(), token("https://analysis.windows.net/powerbi/api")
    url = f"{POWERBI}/groups/{state['workspace_id']}/datasets/{state['semantic_model_id']}/executeQueries"
    figures = run_dax(url, bearer, VERIFY_FIGURES_DAX)
    totals = run_dax(url, bearer, VERIFY_TOTALS_DAX)[0]
    expected, expected_totals = expected_figures()
    problems = []
    seen = set()
    for row in figures:
        key = (str(row["DimDate[MonthStart]"])[:10], row["DimProgram[program_id]"])
        seen.add(key)
        want = expected.get(key)
        if want is None:
            problems.append(f"service has {key}, the Python copy does not")
            continue
        for field in ("Households", "Services", "NewHouseholds"):
            if row.get(f"[{field}]") != want[field]:
                problems.append(f"{key} {field}: service {row.get(f'[{field}]')}, Python {want[field]}")
        if abs((row.get("[Units]") or 0) - want["Units"]) > 0.01:
            problems.append(f"{key} Units: service {row.get('[Units]')}, Python {want['Units']}")
    problems += [f"Python has {k}, the service does not" for k in expected if k not in seen]
    for field, want in expected_totals.items():
        if totals.get(f"[{field}]") != want:
            problems.append(f"{field}: service {totals.get(f'[{field}]')}, Python {want}")
    if problems:
        raise ServiceError("The service and the Python copy disagree:\n  " + "\n  ".join(problems))
    print(f"Verified: {len(seen)} month and program figures and the load totals match the Python copy exactly.")


def schedule(_args: argparse.Namespace) -> None:
    state, bearer = load_state(), token("https://analysis.windows.net/powerbi/api")
    plan = json.loads((ROOT / "config" / "publish.json").read_text(encoding="utf-8"))["refresh_schedule"]
    url = f"{POWERBI}/groups/{state['workspace_id']}/datasets/{state['semantic_model_id']}/refreshSchedule"
    call("PATCH", url, bearer, {"value": {"enabled": True, "days": plan["days"], "times": plan["times"],
                                          "localTimeZoneId": plan["time_zone"], "notifyOption": "MailOnFailure"}})
    print(f"Scheduled refresh on: {', '.join(plan['days'])} at {', '.join(plan['times'])} ({plan['time_zone']}).")


STEPS = {"deploy": deploy, "refresh": refresh, "verify": verify, "schedule": schedule}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", help="Workspace name (needed for deploy)")
    parser.add_argument("--site-url", help="SharePoint site holding the export folder (needed for deploy)")
    parser.add_argument("--folder-name", default="Shared Documents/Monthly Report Autopilot Sample",
                        help="Library and folder path on the site")
    parser.add_argument("--steps", nargs="+", choices=list(STEPS), default=["deploy", "refresh", "verify", "schedule"])
    args = parser.parse_args()
    if "deploy" in args.steps and not (args.workspace and args.site_url):
        parser.error("deploy needs --workspace and --site-url")
    try:
        for step in args.steps:
            print(f"\n== {step}")
            STEPS[step](args)
    except ServiceError as error:
        print(f"\nStopped: {error}", file=sys.stderr)
        return 1
    print("\nLast step, by hand: open the report, File > Embed report > Publish to web (public). "
          "Paste the link into config/publish.json as publish_to_web_url, then run scripts/build_preview.py.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
