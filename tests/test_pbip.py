"""The Power BI project is consistent with itself, with the cleaning rules and with the Power Query files.

These checks run without Power BI. They prove every reference resolves and that the M carries
every rule; the M itself runs only in Power BI (see docs/publish-runbook.md and
scripts/publish_to_service.py --verify, which compares the service's totals with the Python copy).
"""

import filecmp
import json
import re

import pytest

import build_pbip
import power_query as pq
from rules import ROOT, load_rules, norm_text

PROJECT = ROOT / "powerbi" / build_pbip.PROJECT
MODEL = PROJECT / f"{build_pbip.PROJECT}.SemanticModel" / "definition"
REPORT = PROJECT / f"{build_pbip.PROJECT}.Report" / "definition"


def unquote(name):
    return name[1:-1] if name.startswith("'") else name


@pytest.fixture(scope="module")
def model():
    tables, measures, expressions = {}, set(), []
    for path in (MODEL / "tables").glob("*.tmdl"):
        text = path.read_text(encoding="utf-8")
        table = unquote(re.match(r"table (.+)", text).group(1).strip())
        columns = set()
        for line in text.splitlines():
            column = re.match(r"\tcolumn ('[^']+'|\S+)$", line)
            measure = re.match(r"\tmeasure ('[^']+'|\S+) = (.+)$", line)
            if column:
                columns.add(unquote(column.group(1)))
            if measure:
                measures.add(unquote(measure.group(1)))
                expressions.append(measure.group(2))
        tables[table] = columns
    return {"tables": tables, "measures": measures, "expressions": expressions}


def test_committed_project_and_power_query_match_a_fresh_build(tmp_path):
    build_pbip.build(tmp_path, pq_out=tmp_path / "powerquery")

    def differences(cmp):
        found = cmp.left_only + cmp.right_only + cmp.diff_files
        for sub in cmp.subdirs.values():
            found += differences(sub)
        return found

    assert differences(filecmp.dircmp(tmp_path / build_pbip.PROJECT, PROJECT)) == []
    assert differences(filecmp.dircmp(tmp_path / "powerquery", ROOT / "powerquery")) == []


def test_all_json_parses():
    files = [p for p in PROJECT.rglob("*") if p.suffix in (".json", ".pbip", ".pbir", ".pbism")]
    assert len(files) > 20
    for path in files:
        json.loads(path.read_text(encoding="utf-8"))


def test_every_dax_reference_resolves(model):
    for expression in model["expressions"]:
        for table, column in re.findall(r"('[^']+'|\b[A-Za-z]\w*)\[([^\]]+)\]", expression):
            assert column in model["tables"].get(unquote(table), set()), f"{table}[{column}] in: {expression}"
        for name in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", expression):
            assert name in model["measures"], f"[{name}] is not a measure: {expression}"


def test_every_visual_field_resolves(model):
    visuals = list(REPORT.rglob("visual.json"))
    assert len(visuals) == sum(len(p[2]) for p in build_pbip.PAGES)
    for path in visuals:
        text = path.read_text(encoding="utf-8")
        for entity, prop in re.findall(r'"Entity": "([^"]+)"\s*}\s*},\s*"Property": "([^"]+)"', text):
            if entity == build_pbip.MEASURE_TABLE:
                assert prop in model["measures"], (path, prop)
            else:
                assert prop in model["tables"][entity], (path, entity, prop)


def test_relationships_point_at_real_columns(model):
    for from_table, from_col, to_table, to_col in build_pbip.RELATIONSHIPS:
        assert from_col in model["tables"][from_table]
        assert to_col in model["tables"][to_table]


def test_the_m_carries_every_cleaning_rule():
    rules = load_rules()
    m = (MODEL / "expressions.tmdl").read_text(encoding="utf-8")
    for canonical, aliases in rules["header_aliases"].items():
        for alias in aliases:
            assert f'#"{norm_text(alias)}" = "{canonical}"' in m, alias
    for item, key in [(s, "site_id") for s in rules["sites"]] + [(p, "program_id") for p in rules["programs"]]:
        for alias in item["aliases"]:
            assert f'#"{norm_text(alias)}" = "{item[key]}"' in m, alias
    for label in rules["footer_markers"]["records"] + rules["footer_markers"]["units"]:
        assert f'"{norm_text(label)}"' in m


def test_every_query_the_m_calls_is_defined():
    rules = load_rules()
    defined = {name for name, _, _ in pq.queries(rules, "sharepoint")} | {"SharePointSiteUrl", "ExportFolderName"}
    for name, _, m in pq.queries(rules, "sharepoint"):
        for called in re.findall(r"(?<![.\w])(fn[A-Z]\w+|[A-Z]\w*(?:Aliases|Settings|Rows|Files|Flagged|Workbook))\b", m):
            assert called in defined, f"{name} calls {called}"


def test_loaded_columns_match_the_model():
    """Each loaded query's output column list equals its TMDL table's columns."""
    rules = load_rules()
    loaded = {name: m for name, kind, m in pq.queries(rules, "sharepoint") if kind == "table"}
    expected_from_m = {
        "FactService": re.search(r'Table\.SelectColumns\(Kept, \{([^}]+)\}', loaded["FactService"], re.S).group(1),
        "FactTarget": re.search(r"type table \[([^\]]+)\]", loaded["FactTarget"]).group(1),
        "MonthlyNote": re.search(r"type table \[([^\]]+)\]", loaded["MonthlyNote"]).group(1),
        "DimSite": re.search(r"type table \[([^\]]+)\]", loaded["DimSite"]).group(1),
        "DimProgram": re.search(r"type table \[([^\]]+)\]", loaded["DimProgram"]).group(1),
    }
    for table, text in expected_from_m.items():
        names = re.findall(r'"?(\w+)"?\s*(?:=|,|$)', text.replace("\n", " "))
        names = [n for n in names if n not in {"text", "date", "Int64", "Type", "number", "nullable"}]
        assert names == [c.name for c in build_pbip.TABLES[table]], table
    audit_columns = re.findall(r'\{"(\w+)", (?:type \w+|Int64\.Type)\}', loaded["LoadAudit"])
    assert audit_columns + ["ties"] != []
    assert set(audit_columns) | {"ties"} == {c.name for c in build_pbip.TABLES["LoadAudit"]}


def test_data_source_is_parameters_only():
    m = (MODEL / "expressions.tmdl").read_text(encoding="utf-8")
    assert "IsParameterQuery = true" in m
    assert "SharePoint.Contents(SharePointSiteUrl" in m
    assert len(re.findall(r"https://", m)) == 1, "the only URL in the model is the site parameter's default"


def test_folder_mode_swaps_only_the_source(tmp_path):
    build_pbip.build(tmp_path, source="folder", local_folder="C:\\Reports\\Exports", pq_out=tmp_path / "pq")
    m = (tmp_path / build_pbip.PROJECT / f"{build_pbip.PROJECT}.SemanticModel" / "definition" / "expressions.tmdl").read_text()
    assert 'expression ExportFolder = "C:/Reports/Exports"' in m
    assert "Folder.Files(ExportFolder)" in m and "SharePoint." not in m
