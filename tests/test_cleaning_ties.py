"""The cleaned totals tie to the raw exports: to each file's own footer, and to the generator's truth."""

import json
import shutil
from collections import defaultdict

import pytest
from openpyxl import Workbook, load_workbook

import clean_exports
from clean_exports import ExportFormatError, clean_folder
from rules import EXPORTS_DIR, ROOT

TRUTH = json.loads((ROOT / "sample-data" / "truth.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def cleaned():
    return clean_folder()


def naive_service_rows(path):
    """An independent raw count: any cell anywhere in the file that looks like a Service ID."""
    wb = load_workbook(path, read_only=True, data_only=True)
    ids = [v for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for v in row
           if isinstance(v, str) and v.startswith("SVC-")]
    wb.close()
    return ids


def test_every_file_ties_to_its_own_footer(cleaned):
    _, audits = cleaned
    assert len(audits) == 7
    for audit in audits:
        assert audit.ties, audit


def test_footers_match_an_independent_raw_count():
    for name, control in TRUTH["controls"].items():
        assert len(naive_service_rows(EXPORTS_DIR / name)) == control["records"], name


def test_kept_rows_equal_footer_totals_minus_duplicates(cleaned):
    rows, audits = cleaned
    assert len(rows) == sum(a.control_records for a in audits) - sum(a.duplicate_rows for a in audits)
    kept_units = round(sum(r.units or 0 for r in rows), 2)
    assert kept_units == pytest.approx(sum(a.kept_units for a in audits), abs=0.01)


def test_duplicates_are_exactly_the_resent_file_and_the_september_overlap(cleaned):
    _, audits = cleaned
    by_file = {a.source_file: a for a in audits}
    assert by_file["Service Log Aug 2026_resent.xlsx"].duplicate_rows == TRUTH["controls"]["Service Log Aug 2026.xlsx"]["records"]
    overlap = by_file["Service Log Sep 2026.xlsx"].duplicate_rows
    assert overlap == TRUTH["controls"]["Service Log Sep 2026.xlsx"]["records"] - TRUTH["months"]["2026-09"]["services"]
    assert sum(a.duplicate_rows for a in audits) == by_file["Service Log Aug 2026_resent.xlsx"].duplicate_rows + overlap


def test_one_row_per_service_and_nothing_unmapped(cleaned):
    rows, audits = cleaned
    assert len({r.service_id for r in rows}) == len(rows) == TRUTH["total_services"]
    assert sum(a.unmapped_rows for a in audits) == 0
    assert sum(a.missing_units_rows for a in audits) == len(TRUTH["blanked_units"])


def test_every_month_program_and_site_matches_the_truth(cleaned):
    rows, _ = cleaned
    groups = defaultdict(list)
    for r in rows:
        groups[(f"{r.service_date:%Y-%m}", r.program_id)].append(r)
        groups[(f"{r.service_date:%Y-%m}", r.program_id, r.site_id)].append(r)
    for month, truth in TRUTH["months"].items():
        for program, expected in truth["programs"].items():
            got = groups[(month, program)]
            assert len(got) == expected["services"], (month, program)
            assert len({r.household_id for r in got}) == expected["households"], (month, program)
            assert len({r.household_id for r in got if r.first_visit}) == expected["new_households"], (month, program)
            assert round(sum(r.units or 0 for r in got), 2) == pytest.approx(expected["units"], abs=0.01), (month, program)
            for site, site_expected in expected["by_site"].items():
                site_rows = groups[(month, program, site)]
                assert len(site_rows) == site_expected["services"], (month, program, site)
                assert len({r.household_id for r in site_rows}) == site_expected["households"], (month, program, site)


def test_a_file_with_no_recognizable_header_stops_the_load(tmp_path):
    wb = Workbook()
    wb.active.append(["Something", "Else", "Entirely"])
    wb.active.append([1, 2, 3])
    wb.save(tmp_path / "Service Log Nov 2026.xlsx")
    with pytest.raises(ExportFormatError):
        clean_folder(tmp_path)


def test_an_unknown_site_is_flagged_and_the_file_still_ties(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.append(["Service ID", "Service Date", "Site", "Program", "Household ID", "Household Size", "Service Type", "Units", "First Visit"])
    ws.append(["SVC-900001", "11/02/2026", "Riverbend East", "Food Pantry", "CH-9999", 2, "Grocery pickup", 30, "Y"])
    ws.append(["Total Records:", 1])
    ws.append(["Total Units:", 30])
    wb.save(tmp_path / "Service Log Nov 2026.xlsx")
    rows, audits = clean_folder(tmp_path)
    assert rows[0].site_id == "UNMAPPED"
    assert audits[0].unmapped_rows == 1 and audits[0].ties


def test_a_renamed_column_is_one_line_in_the_rules(tmp_path, monkeypatch):
    wb = Workbook()
    ws = wb.active
    ws.append(["Visit Ref", "Service Date", "Site", "Program", "Household ID", "Household Size", "Service Type", "Units", "First Visit"])
    ws.append(["SVC-900002", "11/03/2026", "North", "Pantry", "CH-9998", 1, "Grocery pickup", 22, "N"])
    ws.append(["Total Records:", 1])
    ws.append(["Total Units:", 22])
    wb.save(tmp_path / "Service Log Nov 2026.xlsx")
    rules = json.loads(json.dumps(clean_exports.load_rules()))
    rules["header_aliases"]["service_id"].append("Visit Ref")
    monkeypatch.setattr(clean_exports, "load_rules", lambda: rules)
    rows, audits = clean_folder(tmp_path)
    assert rows[0].service_id == "SVC-900002" and audits[0].ties


def test_lock_files_and_other_workbooks_are_ignored(tmp_path):
    for name in ("Service Log May 2026.xlsx", "Program Targets FY27.xlsx"):
        shutil.copy(EXPORTS_DIR / name, tmp_path / name)
    (tmp_path / "~$Service Log May 2026.xlsx").write_bytes(b"lock")
    (tmp_path / "Board Deck Notes.xlsx").write_bytes(b"not an export")
    _, audits = clean_folder(tmp_path)
    assert [a.source_file for a in audits] == ["Service Log May 2026.xlsx"]


def write_log(path, rows, footer_units):
    wb = Workbook()
    ws = wb.active
    ws.append(["Service ID", "Service Date", "Site", "Program", "Household ID", "Household Size", "Service Type", "Units", "First Visit"])
    for row in rows:
        ws.append(row)
    ws.append(["Total Records:", len(rows)])
    ws.append(["Total Units:", footer_units])
    wb.save(path)


def test_rows_with_no_service_id_are_kept_and_flagged(tmp_path):
    write_log(tmp_path / "Service Log Nov 2026.xlsx", [
        [None, "11/02/2026", "North", "Food Pantry", "CH-0001", 2, "Grocery pickup", 30, "N"],
        [None, "11/03/2026", "North", "Food Pantry", None, 2, "Grocery pickup", 20, "N"],
    ], 50)
    rows, audits = clean_folder(tmp_path)
    assert len(rows) == 2 and audits[0].duplicate_rows == 0
    assert audits[0].missing_id_rows == 2 and audits[0].ties
    assert rows[1].household_id == ""


def test_negative_units_keep_their_sign(tmp_path):
    write_log(tmp_path / "Service Log Nov 2026.xlsx", [
        ["SVC-900010", "11/02/2026", "North", "Food Pantry", "CH-0001", 2, "Correction", "-5", "N"],
        ["SVC-900011", "11/02/2026", "North", "Food Pantry", "CH-0002", 2, "Correction", "(4 lbs)", "N"],
        ["SVC-900012", "11/02/2026", "North", "Food Pantry", "CH-0003", 2, "Grocery pickup", "30 lbs", "N"],
    ], 21)
    rows, audits = clean_folder(tmp_path)
    assert [r.units for r in rows] == [-5.0, -4.0, 30.0] and audits[0].ties


def test_targets_from_two_fiscal_years_combine_and_lock_files_are_skipped(tmp_path):
    shutil.copy(EXPORTS_DIR / "Program Targets FY27.xlsx", tmp_path / "Program Targets FY27.xlsx")
    shutil.copy(EXPORTS_DIR / "Program Targets FY27.xlsx", tmp_path / "Program Targets FY28.xlsx")
    (tmp_path / "~$Program Targets FY27.xlsx").write_bytes(b"lock")
    targets, notes = clean_exports.read_targets(tmp_path)
    one_year, _ = clean_exports.read_targets(EXPORTS_DIR)
    assert len(targets) == 2 * len(one_year)


def test_dates_parse_from_every_form_excel_gives():
    from datetime import date as d
    assert clean_exports.parse_date(46268) == d(2026, 9, 3)
    assert clean_exports.parse_date("09/03/2026") == d(2026, 9, 3)
    assert clean_exports.parse_date("2026-09-03") == d(2026, 9, 3)
