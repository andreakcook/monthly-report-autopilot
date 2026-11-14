#!/usr/bin/env python3
"""Write the Power BI project (.pbip: TMDL semantic model and PBIR report) and powerquery/*.pq.

Follows the conventions of program-outcomes-scorecard and powerbi-build-pipeline: one TMDL
file per table, the data source as parameters, typed columns, and lineage tags derived from
names (uuid5) so a rebuild produces no diff. What is new here: the M does the cleaning itself,
generated from config/cleaning_rules.json, so the rules a person edits and the query that runs
are the same thing.

Usage:
  python3 scripts/build_pbip.py                                   # SharePoint source (the default)
  python3 scripts/build_pbip.py --site-url https://x.sharepoint.com/sites/Reports --folder-name "Monthly Exports"
  python3 scripts/build_pbip.py --source folder --local-folder "C:/Reports/Monthly Exports"
"""

from __future__ import annotations

import argparse
import json
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

import power_query as pq
from rules import ROOT, load_rules

PROJECT = "MonthlyReportAutopilot"
NAMESPACE = uuid.UUID("3b0a5d1e-7c2f-4e8a-9b6d-1f2e3d4c5b6a")
MEASURE_TABLE = "Report Measures"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"


def tag(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, "/".join(parts)))


def quote(name: str) -> str:
    return f"'{name}'" if not name.replace("_", "").isalnum() else name


@dataclass(frozen=True)
class Column:
    name: str
    dtype: str
    hidden: bool = False
    fmt: str = ""
    sort_by: str = ""
    summarize: str = "none"


TABLES: dict[str, tuple[Column, ...]] = {
    "FactService": (
        Column("service_id", "string"), Column("service_date", "dateTime", hidden=True, fmt="yyyy-mm-dd"),
        Column("site_id", "string", hidden=True), Column("program_id", "string", hidden=True),
        Column("household_id", "string"), Column("household_size", "int64"), Column("service_type", "string"),
        Column("units", "double", fmt="#,0.0", summarize="sum"), Column("first_visit", "int64"),
        Column("source_file", "string")),
    "LoadAudit": (
        Column("source_file", "string"), Column("file_order", "int64"), Column("sheet_used", "string"),
        Column("title_rows", "int64"), Column("blank_rows", "int64"), Column("footer_rows", "int64"),
        Column("data_rows", "int64"), Column("control_records", "double", fmt="#,0"),
        Column("control_units", "double", fmt="#,0.0"), Column("raw_units", "double", fmt="#,0.0"),
        Column("duplicate_rows", "int64"), Column("kept_rows", "int64"), Column("kept_units", "double", fmt="#,0.0"),
        Column("unmapped_rows", "int64"), Column("missing_units_rows", "int64"), Column("missing_id_rows", "int64"),
        Column("ties", "int64")),
    "FactTarget": (
        Column("month_start", "dateTime", hidden=True, fmt="yyyy-mm-dd"), Column("program_id", "string", hidden=True),
        Column("households_target", "int64")),
    "MonthlyNote": (
        Column("month_start", "dateTime", fmt="mmm yyyy"), Column("program_id", "string", hidden=True),
        Column("site_id", "string", hidden=True), Column("note", "string")),
    "DimSite": (Column("site_id", "string"), Column("site_name", "string", sort_by="sort_order"),
                Column("sort_order", "int64", hidden=True)),
    "DimProgram": (Column("program_id", "string"), Column("program_name", "string", sort_by="sort_order"),
                   Column("sort_order", "int64", hidden=True), Column("unit_label", "string")),
    "DimDate": (Column("Date", "dateTime", fmt="yyyy-mm-dd"), Column("MonthStart", "dateTime", fmt="mmm yyyy"),
                Column("MonthLabel", "string", sort_by="MonthSort"), Column("MonthSort", "int64", hidden=True),
                Column("Year", "int64")),
}

RELATIONSHIPS = (
    ("FactService", "service_date", "DimDate", "Date"),
    ("FactService", "site_id", "DimSite", "site_id"),
    ("FactService", "program_id", "DimProgram", "program_id"),
    ("FactTarget", "month_start", "DimDate", "Date"),
    ("FactTarget", "program_id", "DimProgram", "program_id"),
    ("MonthlyNote", "month_start", "DimDate", "Date"),
    ("MonthlyNote", "program_id", "DimProgram", "program_id"),
    ("MonthlyNote", "site_id", "DimSite", "site_id"),
)

# The report month is the latest month with data inside whatever month the slicer allows,
# ignoring program and site, so every row of a matrix compares the same two months.
MONTH_WINDOW = "VAR S = [Report Month Start] RETURN CALCULATE ( {base}, DATESBETWEEN ( DimDate[Date], S, EOMONTH ( S, 0 ) ) )"
PRIOR_WINDOW = ("VAR S = EDATE ( [Report Month Start], -1 ) RETURN "
                "CALCULATE ( {base}, DATESBETWEEN ( DimDate[Date], S, EOMONTH ( S, 0 ) ) )")

# (name, DAX, format, display folder). Each has a Python twin in scripts/report.py.
MEASURES: tuple[tuple[str, str, str, str], ...] = (
    ("Households Served", "DISTINCTCOUNT ( FactService[household_id] )", "#,0", "Core"),
    ("Services Delivered", "COUNTROWS ( FactService )", "#,0", "Core"),
    ("New Households", "CALCULATE ( DISTINCTCOUNT ( FactService[household_id] ), FactService[first_visit] = 1 )", "#,0", "Core"),
    ("Units Delivered", "SUM ( FactService[units] )", "#,0.0", "Core"),
    ("Households Target", "SUM ( FactTarget[households_target] )", "#,0", "Core"),
    ("Report Month Start", "VAR D = CALCULATE ( MAX ( FactService[service_date] ), REMOVEFILTERS ( DimProgram ), REMOVEFILTERS ( DimSite ) ) "
                           "RETURN IF ( NOT ISBLANK ( D ), DATE ( YEAR ( D ), MONTH ( D ), 1 ) )", "mmm yyyy", "Report month"),
    ("Report Month Label", 'FORMAT ( [Report Month Start], "mmmm yyyy" )', "", "Report month"),
    ("Prior Month Label", 'FORMAT ( EDATE ( [Report Month Start], -1 ), "mmmm yyyy" )', "", "Report month"),
    ("Households (Month)", MONTH_WINDOW.format(base="[Households Served]"), "#,0", "Report month"),
    ("Households (Prior Month)", PRIOR_WINDOW.format(base="[Households Served]"), "#,0", "Report month"),
    ("Households Change", "IF ( ISBLANK ( [Households (Prior Month)] ), BLANK (), [Households (Month)] - [Households (Prior Month)] )",
     "+#,0;-#,0;0", "What changed"),
    ("Households Change %", "DIVIDE ( [Households Change], [Households (Prior Month)] )", "+0%;-0%;0%", "What changed"),
    ("Services (Month)", MONTH_WINDOW.format(base="[Services Delivered]"), "#,0", "Report month"),
    ("Services (Prior Month)", PRIOR_WINDOW.format(base="[Services Delivered]"), "#,0", "Report month"),
    ("Services Change", "IF ( ISBLANK ( [Services (Prior Month)] ), BLANK (), [Services (Month)] - [Services (Prior Month)] )",
     "+#,0;-#,0;0", "What changed"),
    ("New Households (Month)", MONTH_WINDOW.format(base="[New Households]"), "#,0", "Report month"),
    ("Units (Month)", MONTH_WINDOW.format(base="[Units Delivered]"), "#,0.0", "Report month"),
    ("Pounds of Food (Month)", 'CALCULATE ( [Units (Month)], DimProgram[program_id] = "PANTRY" )', "#,0", "Report month"),
    ("Target (Month)", MONTH_WINDOW.format(base="[Households Target]"), "#,0", "Targets"),
    ("Target Status", 'IF ( ISBLANK ( [Target (Month)] ), BLANK (), IF ( [Households (Month)] >= [Target (Month)], '
                      '"At or above target", "Building toward target" ) )', "", "Targets"),
    ("Programs at Target", "COUNTROWS ( FILTER ( VALUES ( DimProgram[program_id] ), "
                           "NOT ISBLANK ( [Target (Month)] ) && [Households (Month)] >= [Target (Month)] ) ) + 0", "#,0", "Targets"),
    ("Programs with Target", "COUNTROWS ( FILTER ( VALUES ( DimProgram[program_id] ), NOT ISBLANK ( [Target (Month)] ) ) ) + 0",
     "#,0", "Targets"),
    ("Wins Headline", 'FORMAT ( [Programs at Target], "0" ) & " of " & FORMAT ( [Programs with Target], "0" ) '
                      '& " programs at or above their household target in " & [Report Month Label]', "", "Headlines"),
    ("Change Headline", 'VAR C = [Households Change %] RETURN IF ( ISBLANK ( C ), "No prior month to compare with", '
                        '"Households served " & IF ( C >= 0, "up ", "down " ) & FORMAT ( ABS ( C ), "0%" ) & " from " '
                        '& [Prior Month Label] )', "", "Headlines"),
    ("Note This Month", 'IF ( MAX ( MonthlyNote[month_start] ) = [Report Month Start], "This month" )', "", "What changed"),
    ("Files Loaded", "COUNTROWS ( LoadAudit )", "#,0", "Load check"),
    ("Rows Kept", "SUM ( LoadAudit[kept_rows] )", "#,0", "Load check"),
    ("Duplicates Set Aside", "SUM ( LoadAudit[duplicate_rows] )", "#,0", "Load check"),
    ("Rows Needing a Look", "SUM ( LoadAudit[unmapped_rows] ) + SUM ( LoadAudit[missing_units_rows] ) + SUM ( LoadAudit[missing_id_rows] )",
     "#,0", "Load check"),
    ("File Ties", 'IF ( HASONEVALUE ( LoadAudit[source_file] ), IF ( SUM ( LoadAudit[ties] ) = 1, "Ties", "Check this file" ) )',
     "", "Load check"),
    ("Load Check", 'VAR Off = [Files Loaded] - SUM ( LoadAudit[ties] ) RETURN IF ( Off = 0, '
                   '"Every file ties to its own export totals", FORMAT ( Off, "0" ) & " file(s) need a look before this goes out" )',
     "", "Load check"),
)


# ---------------------------------------------------------------- semantic model

def indent_m(text: str, tabs: int) -> list[str]:
    return [("\t" * tabs + line) if line.strip() else "" for line in text.splitlines()]


def table_tmdl(name: str, columns: tuple[Column, ...], m: str) -> str:
    lines = [f"table {quote(name)}", f"\tlineageTag: {tag('table', name)}", ""]
    if name == "DimDate":
        lines.insert(2, "\tdataCategory: Time")
    for c in columns:
        lines += [f"\tcolumn {c.name}", f"\t\tdataType: {c.dtype}"]
        if c.name == "Date" and name == "DimDate":
            lines.append("\t\tisKey")
        if c.fmt:
            lines.append(f"\t\tformatString: {c.fmt}")
        if c.hidden:
            lines.append("\t\tisHidden")
        lines += [f"\t\tlineageTag: {tag('column', name, c.name)}", f"\t\tsummarizeBy: {c.summarize}",
                  f"\t\tsourceColumn: {c.name}"]
        if c.sort_by:
            lines.append(f"\t\tsortByColumn: {c.sort_by}")
        lines.append("")
    lines += [f"\tpartition {quote(name)} = m", "\t\tmode: import", "\t\tsource ="]
    lines += indent_m(m, 4)
    lines.append("")
    return "\n".join(lines)


def measures_tmdl() -> str:
    lines = [f"table {quote(MEASURE_TABLE)}", f"\tlineageTag: {tag('table', MEASURE_TABLE)}", ""]
    for name, expression, fmt, folder in MEASURES:
        lines.append(f"\tmeasure {quote(name)} = {expression}")
        if fmt:
            lines.append(f"\t\tformatString: {fmt}")
        lines += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag('measure', name)}", ""]
    lines += [
        "\tcolumn Placeholder", "\t\tdataType: string", "\t\tisHidden",
        f"\t\tlineageTag: {tag('column', MEASURE_TABLE, 'Placeholder')}", "\t\tsummarizeBy: none",
        "\t\tsourceColumn: Placeholder", "",
        f"\tpartition {quote(MEASURE_TABLE)} = m", "\t\tmode: import",
        "\t\tsource = #table(type table [Placeholder = text], {})", "",
    ]
    return "\n".join(lines)


def expressions_tmdl(params: list[tuple[str, str]], shared: list[tuple[str, str, str]]) -> str:
    lines: list[str] = []
    for name, value in params:
        lines += [f'expression {name} = {pq.m_text(value)} meta [IsParameterQuery = true, Type = "Text", '
                  'IsParameterQueryRequired = true]',
                  f"\tlineageTag: {tag('expression', name)}", "", "\tannotation PBI_ResultType = Text", ""]
    for name, kind, m in shared:
        lines.append(f"expression {name} =")
        lines += indent_m(m, 2)
        lines += [f"\tlineageTag: {tag('expression', name)}", f"\tqueryGroup: {'Functions' if kind == 'function' else 'Staging'}",
                  "", f"\tannotation PBI_ResultType = {'Function' if kind == 'function' else 'Table'}", ""]
    return "\n".join(lines)


def relationships_tmdl() -> str:
    return "\n".join("\n".join([f"relationship {tag('rel', a, b, c)}", f"\tfromColumn: {a}.{b}", f"\ttoColumn: {c}.{d}", ""])
                     for a, b, c, d in RELATIONSHIPS)


def model_tmdl() -> str:
    names = list(TABLES) + [MEASURE_TABLE]
    return "\n".join([
        "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tdiscourageImplicitMeasures", "",
        "queryGroup Functions", "", "queryGroup Staging", "",
        *[f"ref table {quote(n)}" for n in names], "",
    ])


# ---------------------------------------------------------------- report (PBIR)

# What a column header says on the report, where the model name is not plain language.
LABELS = {
    "program_name": "Program", "site_name": "Site", "unit_label": "Unit", "note": "Note",
    "MonthLabel": "Month", "source_file": "File", "data_rows": "Data rows", "duplicate_rows": "Duplicates",
    "kept_rows": "Kept", "control_records": "Footer count", "Households (Month)": "Households",
    "Households (Prior Month)": "Last month", "Target (Month)": "Target", "Households Change %": "Change %",
    "Households Change": "Change", "Units (Month)": "Units", "Note This Month": "Month",
}


def projection(kind: str, entity: str, prop: str) -> dict:
    item = {"field": {kind: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
            "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}
    if prop in LABELS:
        item["displayName"] = LABELS[prop]
    return item


def col(entity: str, prop: str) -> dict:
    return projection("Column", entity, prop)


def mea(prop: str) -> dict:
    return projection("Measure", MEASURE_TABLE, prop)


def literal(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


TEXT_CARDS = {"Wins Headline", "Change Headline", "Load Check"}


def visual_objects(vtype: str, roles: dict[str, list[dict]]) -> dict:
    """Cards drop the field name under the value; sentence cards use a smaller font so they fit;
    slicers are a dropdown with the visual title as their only label."""
    if vtype == "card":
        measures = {p["nativeQueryRef"] for p in roles.get("Values", [])}
        objects = {"categoryLabels": [{"properties": {"show": literal("false")}}]}
        if measures & TEXT_CARDS:
            objects["labels"] = [{"properties": {"fontSize": literal("16D")}}]
        return objects
    if vtype == "slicer":
        return {"data": [{"properties": {"mode": literal("'Dropdown'")}}],
                "header": [{"properties": {"show": literal("false")}}]}
    return {}


def visual(name: str, vtype: str, box: tuple[int, int, int, int], roles: dict[str, list[dict]], title: str, z: int,
           sort: tuple[dict, str] | None = None) -> dict:
    x, y, w, h = box
    query: dict = {"queryState": {role: {"projections": items} for role, items in roles.items()}}
    if sort:
        query["sortDefinition"] = {"sort": [{"field": sort[0]["field"], "direction": sort[1]}], "isDefaultSort": False}
    return {
        "$schema": f"{SCHEMA}/visualContainer/1.3.0/schema.json",
        "name": name,
        "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z},
        "visual": {
            "visualType": vtype,
            "query": query,
            **({"objects": visual_objects(vtype, roles)} if visual_objects(vtype, roles) else {}),
            "visualContainerObjects": {"title": [{"properties": {
                "show": {"expr": {"Literal": {"Value": "true"}}},
                "text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]},
            "drillFilterOtherVisuals": True,
            **({"syncGroup": {"groupName": SLICER_SYNC_GROUP, "fieldChanges": True, "filterChanges": True}}
               if vtype == "slicer" else {}),
        },
    }


PROGRAM = col("DimProgram", "program_name")
SITE = col("DimSite", "site_name")
MONTH = col("DimDate", "MonthLabel")

PAGES = (
    ("monthly_summary", "Monthly Summary", (
        ("wins_headline", "card", (24, 16, 880, 88), {"Values": [mea("Wins Headline")]}, "Wins first", None),
        ("month_slicer", "slicer", (920, 16, 336, 88), {"Values": [MONTH]}, "Report month (leave blank for the latest)", None),
        ("households_card", "card", (24, 120, 300, 104), {"Values": [mea("Households (Month)")]}, "Households served", None),
        ("services_card", "card", (340, 120, 300, 104), {"Values": [mea("Services (Month)")]}, "Services delivered", None),
        ("new_card", "card", (656, 120, 300, 104), {"Values": [mea("New Households (Month)")]}, "New households", None),
        ("pounds_card", "card", (972, 120, 284, 104), {"Values": [mea("Pounds of Food (Month)")]}, "Pounds of food distributed", None),
        ("programs_table", "tableEx", (24, 240, 760, 230), {"Values": [
            PROGRAM, mea("Households (Month)"), mea("Target (Month)"), mea("Target Status"),
            mea("Households Change %"), mea("Units (Month)"), col("DimProgram", "unit_label")]},
         "Each program against its household target", (mea("Households (Month)"), "Descending")),
        ("site_bar", "clusteredBarChart", (800, 240, 456, 230), {"Category": [SITE], "Y": [mea("Households (Month)")]},
         "Households served by site", (mea("Households (Month)"), "Descending")),
        ("trend_line", "lineChart", (24, 486, 880, 218), {"Category": [MONTH], "Y": [mea("Households Served")]},
         "Households served, month by month", None),
        ("load_check", "card", (920, 486, 336, 218), {"Values": [mea("Load Check")]}, "Load check", None),
    )),
    ("what_changed", "What Changed and Why", (
        ("change_headline", "card", (24, 16, 880, 88), {"Values": [mea("Change Headline")]}, "Compared with last month", None),
        ("month_slicer_2", "slicer", (920, 16, 336, 88), {"Values": [MONTH]}, "Report month (leave blank for the latest)", None),
        ("change_by_program", "clusteredBarChart", (24, 120, 500, 270),
         {"Category": [PROGRAM], "Y": [mea("Households Change")]},
         "Change in households served, by program", (mea("Households Change"), "Descending")),
        ("movers_table", "tableEx", (540, 120, 716, 270), {"Values": [
            PROGRAM, SITE, mea("Households (Prior Month)"), mea("Households (Month)"),
            mea("Households Change"), mea("Households Change %")]},
         "Where the change came from (largest gains first)", (mea("Households Change"), "Descending")),
        ("notes_table", "tableEx", (24, 406, 640, 298), {"Values": [
            PROGRAM, SITE, col("MonthlyNote", "note"), mea("Note This Month")]},
         "Why, in the program leads' words", None),
        ("audit_table", "tableEx", (680, 406, 576, 298), {"Values": [
            col("LoadAudit", "source_file"), col("LoadAudit", "data_rows"), col("LoadAudit", "duplicate_rows"),
            col("LoadAudit", "kept_rows"), col("LoadAudit", "control_records"), mea("File Ties")]},
         "Load check: every file against its own totals", None),
    )),
)


# The trend shows every month whatever month is picked, so the slicer does not filter it.
NO_FILTER = (("month_slicer", "trend_line"),)
SLICER_SYNC_GROUP = "ReportMonth"


def theme() -> dict:
    return {
        "name": "RiverbendMonthly",
        "dataColors": ["#16304A", "#22C0B2", "#0D7A72", "#6B7893", "#A9B1C1", "#FD6846"],
        "background": "#FFFFFF", "foreground": "#33475B", "tableAccent": "#22C0B2",
        "good": "#0D7A72", "neutral": "#6B7893", "bad": "#FD6846",
        "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "color": "#16304A", "fontSize": 13},
                        "label": {"fontFace": "Segoe UI", "color": "#33475B", "fontSize": 10}},
    }


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_power_query_files(all_queries: list[tuple[str, str, str]], params: list[tuple[str, str]], out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for i, (name, value) in enumerate(params):
        (out / f"00-{i}-{name}.pq").write_text(
            f'// Parameter. Change it in the Power BI service under Settings > Parameters.\n{pq.m_text(value)}\n', encoding="utf-8")
    for i, (name, kind, m) in enumerate(all_queries, start=1):
        header = {"function": "// Function", "staging": "// Staging query (not loaded)", "table": "// Loaded table"}[kind]
        (out / f"{i:02d}-{name}.pq").write_text(f"{header}: {name}\n{m}\n", encoding="utf-8")


def build(out_root: Path, source: str = "sharepoint", site_url: str = pq.DEFAULT_SITE_URL,
          folder_name: str = pq.DEFAULT_FOLDER_NAME, local_folder: str = pq.DEFAULT_LOCAL_FOLDER,
          pq_out: Path | None = None) -> Path:
    rules = load_rules()
    all_queries = pq.queries(rules, source)
    params = pq.parameters(source, site_url, folder_name, local_folder)
    loaded = {name: m for name, kind, m in all_queries if kind == "table"}
    shared = [q for q in all_queries if q[1] != "table"]
    missing = set(TABLES) ^ set(loaded)
    if missing:
        raise ValueError(f"tables and loaded queries disagree: {sorted(missing)}")

    project = out_root / PROJECT
    if project.exists():
        shutil.rmtree(project)
    model = project / f"{PROJECT}.SemanticModel"
    report = project / f"{PROJECT}.Report"
    definition = model / "definition"
    (definition / "tables").mkdir(parents=True)

    write_json(project / f"{PROJECT}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{PROJECT}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    write_json(model / "definition.pbism", {"version": "4.2", "settings": {}})
    (definition / "model.tmdl").write_text(model_tmdl(), encoding="utf-8")
    (definition / "expressions.tmdl").write_text(expressions_tmdl(params, shared), encoding="utf-8")
    (definition / "relationships.tmdl").write_text(relationships_tmdl(), encoding="utf-8")
    for name, columns in TABLES.items():
        (definition / "tables" / f"{name}.tmdl").write_text(table_tmdl(name, columns, loaded[name]), encoding="utf-8")
    (definition / "tables" / f"{MEASURE_TABLE}.tmdl").write_text(measures_tmdl(), encoding="utf-8")

    write_json(report / "definition.pbir", {
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{PROJECT}.SemanticModel"}}})
    rdef = report / "definition"
    write_json(rdef / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write_json(rdef / "report.json", {
        "$schema": f"{SCHEMA}/report/1.2.0/schema.json",
        "layoutOptimization": "None",
        "themeCollection": {"customTheme": {"name": "RiverbendMonthly.json", "reportVersionAtImport": "5.61",
                                            "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": [
            {"name": "RiverbendMonthly.json", "path": "RiverbendMonthly.json", "type": "CustomTheme"}]}],
    })
    write_json(report / "StaticResources" / "RegisteredResources" / "RiverbendMonthly.json", theme())
    write_json(rdef / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p[0] for p in PAGES], "activePageName": PAGES[0][0]})
    for page_name, display, visuals in PAGES:
        page_dir = rdef / "pages" / page_name
        page = {"$schema": f"{SCHEMA}/page/1.3.0/schema.json", "name": page_name, "displayName": display,
                "displayOption": "FitToPage", "height": 720, "width": 1280}
        interactions = [{"source": s, "target": t, "type": "NoFilter"} for s, t in NO_FILTER if s in
                        {v[0] for v in visuals}]
        if interactions:
            page["visualInteractions"] = interactions
        write_json(page_dir / "page.json", page)
        for z, (name, vtype, box, roles, title, sort) in enumerate(visuals):
            write_json(page_dir / "visuals" / name / "visual.json", visual(name, vtype, box, roles, title, z, sort))

    write_power_query_files(all_queries, params, pq_out or ROOT / "powerquery")
    return project


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the Monthly Report Autopilot Power BI project.")
    parser.add_argument("--out", default=str(ROOT / "powerbi"))
    parser.add_argument("--source", choices=("sharepoint", "folder"), default="sharepoint")
    parser.add_argument("--site-url", default=pq.DEFAULT_SITE_URL)
    parser.add_argument("--folder-name", default=pq.DEFAULT_FOLDER_NAME)
    parser.add_argument("--local-folder", default=pq.DEFAULT_LOCAL_FOLDER)
    args = parser.parse_args()
    project = build(Path(args.out), args.source, args.site_url, args.folder_name, args.local_folder)
    print(f"wrote {project}")


if __name__ == "__main__":
    main()
