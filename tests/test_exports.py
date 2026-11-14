"""The sample exports really are messy, in the ways docs/messy-exports.md says they are."""

from datetime import datetime

from openpyxl import load_workbook

from rules import EXPORTS_DIR


def sheet_rows(name, sheet=None):
    wb = load_workbook(EXPORTS_DIR / name, read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
    names = wb.sheetnames
    wb.close()
    return rows, names


def test_seven_exports_and_one_targets_workbook():
    names = sorted(p.name for p in EXPORTS_DIR.glob("*.xlsx"))
    assert len(names) == 8
    assert "Program Targets FY27.xlsx" in names


def test_may_has_title_rows_above_the_header():
    rows, _ = sheet_rows("Service Log May 2026.xlsx")
    assert rows[0][0] == "Riverbend Community Center"
    assert rows[3][0] == "Service ID"


def test_june_has_shouting_headers_with_stray_spaces_on_sheet1():
    rows, names = sheet_rows("ServiceLog_2026-06.xlsx")
    assert names == ["Sheet1"]
    assert rows[0][0] == " SERVICE ID "


def test_july_renamed_and_reordered_the_columns():
    rows, _ = sheet_rows("service log - july 2026 FINAL.xlsx")
    assert rows[0][:3] == ("Date of Service", "Svc ID", "Location")


def test_august_was_sent_twice_with_blank_rows():
    first, _ = sheet_rows("Service Log Aug 2026.xlsx")
    second, _ = sheet_rows("Service Log Aug 2026_resent.xlsx")
    assert first == second
    assert sum(1 for r in first[4:] if all(v is None for v in r)) >= 15


def test_september_repeats_late_august_and_types_things_differently():
    rows, _ = sheet_rows("Service Log Sep 2026.xlsx")
    data = [r for r in rows[4:] if r[0] and str(r[0]).startswith("SVC-")]
    dates = [r[1] for r in data]
    assert any(isinstance(d, datetime) and d.month == 8 for d in dates)
    assert any(isinstance(d, str) and "/" in d for d in dates)
    assert any(isinstance(r[7], str) and r[7].endswith("lbs") for r in data)
    assert {"North", "Downtown Branch", "RIVERBEND LAKESIDE"} <= {r[2] for r in data}


def test_october_has_a_summary_tab_first_and_a_new_column():
    rows, names = sheet_rows("Service Log Oct 2026.xlsx", "Service Log")
    assert names[0] == "Summary"
    assert "Referral Source" in rows[3]
    units_col = rows[3].index("Units")
    data = [r for r in rows[4:] if r[0] and str(r[0]).startswith("SVC-")]
    assert sum(1 for r in data if r[units_col] is None) == 6
    assert {"food pantry", "Afterschool"} & {r[3] for r in data}
