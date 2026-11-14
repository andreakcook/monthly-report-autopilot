"""The report's measures, computed in Python from the cleaned rows.

Each function here has a DAX twin of the same name in build_pbip.MEASURES. The preview reads
these figures, the tests compare them to the generator's truth file, and
publish_to_service.py --verify compares them to what the Power BI service returns.
"""

from __future__ import annotations

from datetime import date

from clean_exports import Row, clean_folder, read_targets
from rules import load_rules


def month_start(day: date) -> date:
    return date(day.year, day.month, 1)


def prior_month(start: date) -> date:
    return date(start.year - (start.month == 1), 12 if start.month == 1 else start.month - 1, 1)


def label(start: date) -> str:
    return start.strftime("%B %Y")


def summarize(rows: list[Row]) -> dict:
    return {
        "services": len(rows),
        "households": len({r.household_id for r in rows}),
        "new_households": len({r.household_id for r in rows if r.first_visit}),
        "units": round(sum(r.units or 0 for r in rows), 2),
    }


def change(now: dict, before: dict, key: str) -> dict:
    delta = now[key] - before[key]
    return {"now": now[key], "prior": before[key], "change": round(delta, 2),
            "change_pct": round(delta / before[key], 4) if before[key] else None}


def build_report(rows: list[Row] | None = None, report_month: date | None = None) -> dict:
    """Everything both report pages show, for one report month (default: the latest month with data)."""
    if rows is None:
        rows, audits = clean_folder()
    else:
        audits = []
    targets, notes = read_targets()
    rules = load_rules()
    programs = sorted(rules["programs"], key=lambda p: p["sort_order"])
    sites = sorted(rules["sites"], key=lambda s: s["sort_order"])
    months = sorted({month_start(r.service_date) for r in rows})
    current = report_month or months[-1]
    previous = prior_month(current)

    def rows_for(start: date, program: str | None = None, site: str | None = None) -> list[Row]:
        return [r for r in rows if month_start(r.service_date) == start
                and (program is None or r.program_id == program) and (site is None or r.site_id == site)]

    target_for = {(t["month_start"], t["program_id"]): t["households_target"] for t in targets}
    now, before = summarize(rows_for(current)), summarize(rows_for(previous))

    program_rows = []
    for p in programs:
        pid = p["program_id"]
        n, b = summarize(rows_for(current, pid)), summarize(rows_for(previous, pid))
        target = target_for.get((current, pid))
        program_rows.append({
            "program_id": pid, "program_name": p["program_name"], "unit_label": p["unit_label"],
            "households": change(n, b, "households"), "services": change(n, b, "services"),
            "units": change(n, b, "units"), "new_households": n["new_households"],
            "target": target, "target_met": None if target is None else n["households"] >= target,
        })

    site_rows = []
    for p in programs:
        for s in sites:
            n = summarize(rows_for(current, p["program_id"], s["site_id"]))
            b = summarize(rows_for(previous, p["program_id"], s["site_id"]))
            if n["services"] or b["services"]:
                site_rows.append({"program_name": p["program_name"], "site_name": s["site_name"],
                                  "households": change(n, b, "households"), "services": change(n, b, "services")})
    site_rows.sort(key=lambda r: -r["households"]["change"])

    with_target = [p for p in program_rows if p["target"] is not None]
    at_target = [p for p in with_target if p["target_met"]]
    trend = [{"month": m.isoformat(), "label": m.strftime("%b %Y"), **summarize(rows_for(m))} for m in months]
    by_site_now = [{"site_name": s["site_name"], "households": summarize(rows_for(current, site=s["site_id"]))["households"]}
                   for s in sites]
    site_names = {s["site_id"]: s["site_name"] for s in sites}
    program_names = {p["program_id"]: p["program_name"] for p in programs}

    return {
        "report_month": current.isoformat(), "report_month_label": label(current),
        "prior_month_label": label(previous),
        "totals": {key: change(now, before, key) for key in ("households", "services", "new_households", "units")},
        "pounds": change(summarize(rows_for(current, "PANTRY")), summarize(rows_for(previous, "PANTRY")), "units"),
        "programs_at_target": len(at_target), "programs_with_target": len(with_target),
        "wins_headline": (f"{len(at_target)} of {len(with_target)} programs at or above their household target "
                          f"in {label(current)}"),
        "programs": program_rows, "movers": site_rows, "trend": trend, "by_site": by_site_now,
        "notes": [{"program_name": program_names.get(n["program_id"], n["program_id"]),
                   "site_name": site_names.get(n["site_id"], n["site_id"]), "note": n["note"]}
                  for n in notes if n["month_start"] == current],
        "audit": [{"source_file": a.source_file, "data_rows": a.data_rows, "duplicate_rows": a.duplicate_rows,
                   "kept_rows": a.kept_rows, "control_records": a.control_records, "blank_rows": a.blank_rows,
                   "title_rows": a.title_rows, "missing_units_rows": a.missing_units_rows,
                   "unmapped_rows": a.unmapped_rows, "ties": a.ties} for a in audits],
    }
