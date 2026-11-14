#!/usr/bin/env python3
"""Generate six months of messy monthly Service Log exports for the fictional Riverbend Community Center.

Each file breaks the pattern a little differently, the way real exports drift over a year:
title rows, renamed or reordered headers, a re-sent duplicate file, an overlapping date range,
dates and units stored as text, an added column, a summary sheet placed first, and blank cells.
The catalog is in docs/messy-exports.md.

Writes:
  sample-data/exports/*.xlsx          the exports, as someone would drop them in the shared folder
  sample-data/truth.json              what the clean answer should be, straight from the generator

Usage:
  python3 scripts/generate_exports.py [--seed 20261114]
"""

from __future__ import annotations

import argparse
import calendar
import json
import random
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook

from rules import EXPORTS_DIR, ROOT

TRUTH_PATH = ROOT / "sample-data" / "truth.json"
MONTHS = [(2026, m) for m in range(5, 11)]  # May to October 2026
FIXED_TIMESTAMP = datetime(2026, 11, 1, 6, 0, 0)

PROGRAM_NAMES = {"PANTRY": "Food Pantry", "SWIM": "Youth Swim Lessons",
                 "AFTERSCHOOL": "After-School Club", "SENIOR": "Senior Wellness"}
SITE_NAMES = {"FAC-NORTH": "Riverbend North", "FAC-LAKESIDE": "Riverbend Lakeside",
              "FAC-DOWNTOWN": "Riverbend Downtown"}

# Households served per program, site and month (May..Oct). The October story lives here:
# Saturday pantry hours at Downtown, the fall swim session at Lakeside, and senior classes
# moving from North to Lakeside during floor work.
ACTIVE = {
    ("PANTRY", "FAC-NORTH"):        [120, 125, 130, 132, 128, 133],
    ("PANTRY", "FAC-LAKESIDE"):     [95, 98, 100, 102, 100, 104],
    ("PANTRY", "FAC-DOWNTOWN"):     [140, 145, 150, 152, 150, 178],
    ("SWIM", "FAC-NORTH"):          [20, 32, 34, 8, 12, 22],
    ("SWIM", "FAC-LAKESIDE"):       [26, 40, 42, 10, 14, 46],
    ("AFTERSCHOOL", "FAC-NORTH"):   [22, 0, 0, 18, 24, 25],
    ("AFTERSCHOOL", "FAC-DOWNTOWN"): [24, 0, 0, 20, 26, 27],
    ("SENIOR", "FAC-NORTH"):        [24, 25, 25, 26, 26, 14],
    ("SENIOR", "FAC-LAKESIDE"):     [14, 14, 15, 15, 15, 25],
    ("SENIOR", "FAC-DOWNTOWN"):     [18, 18, 18, 19, 19, 18],
}
# New households each month (never served by that program at that site before).
NEW = {("PANTRY", "FAC-DOWNTOWN"): [10, 9, 11, 9, 8, 32]}
DEFAULT_NEW_SHARE = 0.07

# Weekdays each program meets (Mon=0). Downtown pantry adds Saturday from 2026-10-03.
SCHEDULE = {
    ("PANTRY", "FAC-NORTH"): (1, 3), ("PANTRY", "FAC-LAKESIDE"): (2, 4), ("PANTRY", "FAC-DOWNTOWN"): (0, 2),
    ("SWIM", "FAC-NORTH"): (2, 5), ("SWIM", "FAC-LAKESIDE"): (2, 5),
    ("AFTERSCHOOL", "FAC-NORTH"): (0, 1, 2, 3, 4), ("AFTERSCHOOL", "FAC-DOWNTOWN"): (0, 1, 2, 3, 4),
    ("SENIOR", "FAC-NORTH"): (0, 2, 4), ("SENIOR", "FAC-LAKESIDE"): (0, 2, 4), ("SENIOR", "FAC-DOWNTOWN"): (0, 2, 4),
}
SATURDAY_PANTRY_START = date(2026, 10, 3)
AFTERSCHOOL_START = date(2026, 8, 12)
SWIM_FALL_START = date(2026, 10, 6)
SENIOR_MOVE = (date(2026, 10, 5), date(2026, 10, 30))

TARGETS = {"PANTRY": 380, "SWIM": 55, "AFTERSCHOOL": 45, "SENIOR": 60}
NOTES = [
    (date(2026, 6, 1), "AFTERSCHOOL", "FAC-NORTH", "Club is on summer break in June and July. Summer camp is reported separately."),
    (date(2026, 8, 1), "AFTERSCHOOL", "FAC-DOWNTOWN", "Club started back August 12, so August is a partial month."),
    (date(2026, 8, 1), "SWIM", "FAC-LAKESIDE", "Summer session ended July 31. August has make-up lessons only."),
    (date(2026, 9, 1), "AFTERSCHOOL", "FAC-DOWNTOWN", "First full month of the school year."),
    (date(2026, 9, 1), "SWIM", "FAC-NORTH", "Between sessions. Fall registration opened September 15."),
    (date(2026, 10, 1), "PANTRY", "FAC-DOWNTOWN", "Saturday pantry hours started October 3. Most Saturday households were new to the pantry."),
    (date(2026, 10, 1), "SWIM", "FAC-LAKESIDE", "Fall session started October 6, with two added Saturday classes."),
    (date(2026, 10, 1), "SENIOR", "FAC-NORTH", "Classes met at the Lakeside studio October 5 to 30 while the North floor was refinished."),
    (date(2026, 10, 1), "SENIOR", "FAC-LAKESIDE", "Hosted the North classes during the floor work. Most regulars followed."),
]

STANDARD_HEADERS = ["Service ID", "Service Date", "Site", "Program", "Household ID", "Household Size",
                    "Service Type", "Units", "First Visit"]
FIELDS = ["service_id", "service_date", "site", "program", "household_id", "household_size",
          "service_type", "units", "first_visit"]


@dataclass(frozen=True)
class Record:
    service_id: str
    service_date: date
    site_id: str
    program_id: str
    household_id: str
    household_size: int
    service_type: str
    units: float
    first_visit: bool


def pin_workbook(path: Path) -> None:
    """Rewrite the .xlsx zip with fixed timestamps, so the same seed gives byte-identical files."""
    with zipfile.ZipFile(path) as source:
        entries = [(info.filename, source.read(info.filename)) for info in source.infolist()]
    stamp = FIXED_TIMESTAMP.strftime("%Y-%m-%dT%H:%M:%SZ")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in entries:
            if name == "docProps/core.xml":
                data = re.sub(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]+", lambda m: m.group(1) + stamp.encode(), data)
            info = zipfile.ZipInfo(name, date_time=FIXED_TIMESTAMP.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, data)


# ---------------------------------------------------------------- generate the clean truth

def meeting_days(year: int, month: int, program: str, site: str) -> list[date]:
    days = [date(year, month, d) for d in range(1, calendar.monthrange(year, month)[1] + 1)]
    weekdays = set(SCHEDULE[(program, site)])
    if program == "PANTRY" and site == "FAC-DOWNTOWN":
        result = [d for d in days if d.weekday() in weekdays or (d.weekday() == 5 and d >= SATURDAY_PANTRY_START)]
    else:
        result = [d for d in days if d.weekday() in weekdays]
    if program == "AFTERSCHOOL":
        result = [d for d in result if d >= AFTERSCHOOL_START or d.month == 5]
    if program == "SWIM" and site == "FAC-LAKESIDE" and month == 10:
        result = [d for d in result if d >= SWIM_FALL_START]
    if program == "SENIOR" and month == 10:
        start, end = SENIOR_MOVE
        if site == "FAC-NORTH":
            result = [d for d in result if not start <= d <= end]
    return result


def visits_for(program: str, rng: random.Random, month: int) -> int:
    if program == "PANTRY":
        return rng.choice((1, 1, 2, 2, 3))
    if program == "SWIM":
        return rng.choice((2, 3)) if month in (8, 9) else rng.choice((3, 4, 4))
    if program == "AFTERSCHOOL":
        return rng.randint(5, 9) if month == 8 else rng.randint(9, 17)
    return rng.randint(3, 8)


def units_for(program: str, size: int, rng: random.Random) -> float:
    if program == "PANTRY":
        return round((16 + 5 * size + rng.uniform(-4, 6)) * 2) / 2
    return 1.0


def service_type_for(program: str, rng: random.Random) -> str:
    if program == "PANTRY":
        return rng.choice(("Grocery pickup", "Grocery pickup", "Grocery pickup", "Produce only"))
    return {"SWIM": "Lesson", "AFTERSCHOOL": "Club day", "SENIOR": "Class"}[program]


def generate_records(seed: int) -> list[Record]:
    rng = random.Random(seed)
    sizes: dict[str, int] = {}
    pools: dict[tuple[str, str], list[str]] = {}
    next_household = 1
    for key in ACTIVE:
        pool_size = max(ACTIVE[key]) * 2 + 40
        pools[key] = [f"CH-{n:04d}" for n in range(next_household, next_household + pool_size)]
        for household in pools[key]:
            sizes[household] = rng.choice((1, 1, 2, 2, 3, 3, 4, 4, 5, 6))
        # Families in swim and after-school overlap a little with the pantry, as they would.
        next_household += pool_size - 15

    rows: list[tuple] = []
    for key, counts in ACTIVE.items():
        program, site = key
        pool = pools[key]
        seen = set(rng.sample(pool, int(len(pool) * 0.55)))  # served before May
        for (year, month), active in zip(MONTHS, counts):
            if active == 0:
                continue
            new_target = NEW.get(key, [round(active * DEFAULT_NEW_SHARE)] * 6)[MONTHS.index((year, month))]
            unseen = [h for h in pool if h not in seen]
            new_households = rng.sample(unseen, min(new_target, len(unseen)))
            returning = rng.sample(sorted(seen), active - len(new_households))
            days = meeting_days(year, month, program, site)
            for household in sorted(new_households + returning):
                is_new = household in new_households
                visit_days = sorted(rng.sample(days, min(len(days), visits_for(program, rng, month))))
                for i, day in enumerate(visit_days):
                    rows.append((day, site, program, household, i == 0 and is_new,
                                 service_type_for(program, rng), units_for(program, sizes[household], rng)))
            seen.update(new_households)

    rows.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    return [Record(f"SVC-{100001 + i}", day, site, program, household, sizes[household], stype, units, first)
            for i, (day, site, program, household, first, stype, units) in enumerate(rows)]


# ---------------------------------------------------------------- make each export messy

def month_of(record: Record) -> tuple[int, int]:
    return record.service_date.year, record.service_date.month


def base_row(record: Record) -> dict:
    return {"service_id": record.service_id, "service_date": record.service_date,
            "site": SITE_NAMES[record.site_id], "program": PROGRAM_NAMES[record.program_id],
            "household_id": record.household_id, "household_size": record.household_size,
            "service_type": record.service_type, "units": record.units,
            "first_visit": "Y" if record.first_visit else "N"}


def numeric_units(value: object) -> float:
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return float("".join(ch for ch in str(value) if ch.isdigit() or ch == "."))


@dataclass
class ExportSpec:
    file_name: str
    sheet: str
    headers: list[str]
    order: list[str]
    title_rows: list[str]
    footer_labels: tuple[str, str]
    blank_footer_gap: bool = True
    summary_sheet_first: bool = False


def write_export(path: Path, spec: ExportSpec, rows: list[dict], blank_positions: set[int] = frozenset()) -> dict:
    """Write one workbook. Returns the control totals printed in its footer."""
    wb = Workbook()
    ws = wb.active
    ws.title = spec.sheet
    if spec.summary_sheet_first:
        summary = wb.create_sheet("Summary", 0)
        summary.append(["Riverbend Community Center"])
        summary.append(["Service Log summary. Detail is on the Service Log tab."])
        summary.append(["Records", len(rows)])
    for line in spec.title_rows:
        ws.append([line])
    if spec.title_rows:
        ws.append([])
    ws.append(spec.headers)
    for i, row in enumerate(rows):
        if i in blank_positions:
            ws.append([])
        ws.append([row.get(field) for field in spec.order])
    units_total = round(sum(numeric_units(r.get("units")) for r in rows), 2)
    if spec.blank_footer_gap:
        ws.append([])
    ws.append([spec.footer_labels[0], len(rows)])
    ws.append([spec.footer_labels[1], units_total])
    for column in ws.iter_cols(min_row=1, max_row=1):
        ws.column_dimensions[column[0].column_letter].width = 16
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, date):
                    cell.number_format = "mm/dd/yyyy"
    wb.properties.creator = "Riverbend Service Log export"
    wb.properties.created = FIXED_TIMESTAMP
    wb.properties.modified = FIXED_TIMESTAMP
    wb.save(path)
    pin_workbook(path)
    return {"records": len(rows), "units": units_total}


def build_exports(records: list[Record], out_dir: Path, seed: int) -> tuple[dict[str, dict], set[str]]:
    rng = random.Random(seed + 1)
    by_month: dict[tuple[int, int], list[Record]] = defaultdict(list)
    for record in records:
        by_month[month_of(record)].append(record)
    standard_titles = lambda m: ["Riverbend Community Center",  # noqa: E731
                                 f"Service Log Export: {m:02d}/01/2026 to {m:02d}/{calendar.monthrange(2026, m)[1]}/2026"]
    controls: dict[str, dict] = {}

    for old in out_dir.glob("*.xlsx"):
        old.unlink()

    # May: the clean baseline, with title rows and a footer.
    may = ExportSpec("Service Log May 2026.xlsx", "Service Log", STANDARD_HEADERS, FIELDS, standard_titles(5),
                     ("Total Records:", "Total Units:"))
    controls[may.file_name] = write_export(out_dir / may.file_name, may, [base_row(r) for r in by_month[(2026, 5)]])

    # June: a different person ran it. Upper-case headers with stray spaces, default sheet name, no title.
    june = ExportSpec("ServiceLog_2026-06.xlsx", "Sheet1", [f" {h.upper()} " for h in STANDARD_HEADERS], FIELDS, [],
                      ("TOTAL RECORDS", "TOTAL UNITS"), blank_footer_gap=False)
    controls[june.file_name] = write_export(out_dir / june.file_name, june, [base_row(r) for r in by_month[(2026, 6)]])

    # July: the system was updated. Headers renamed and the columns reordered.
    july_order = ["service_date", "service_id", "site", "program", "household_id", "household_size",
                  "service_type", "units", "first_visit"]
    july_headers = ["Date of Service", "Svc ID", "Location", "Program Name", "HH ID", "HH Size", "Type", "Qty", "First Visit?"]
    july = ExportSpec("service log - july 2026 FINAL.xlsx", "Export", july_headers, july_order, [],
                      ("Record Count", "Total Quantity"))
    controls[july.file_name] = write_export(out_dir / july.file_name, july, [base_row(r) for r in by_month[(2026, 7)]])

    # August: blank rows scattered through the data, and the same export was sent twice.
    aug_rows = [base_row(r) for r in by_month[(2026, 8)]]
    blanks = set(rng.sample(range(1, len(aug_rows)), 15))
    for name in ("Service Log Aug 2026.xlsx", "Service Log Aug 2026_resent.xlsx"):
        spec = ExportSpec(name, "Service Log", STANDARD_HEADERS, FIELDS, standard_titles(8), ("Total Records:", "Total Units:"))
        controls[name] = write_export(out_dir / name, spec, aug_rows, blanks)

    # September: run with the wrong start date, so it repeats Aug 29 to 31. Site names typed
    # three ways, a third of the dates stored as text, and pantry units with "lbs" on them.
    overlap = [r for r in by_month[(2026, 8)] if r.service_date.day >= 29]
    sep_rows = []
    site_variants = {"FAC-NORTH": ["Riverbend North", "North"], "FAC-LAKESIDE": ["Riverbend Lakeside", "RIVERBEND LAKESIDE"],
                     "FAC-DOWNTOWN": ["Riverbend Downtown", "Downtown Branch"]}
    for record in overlap + by_month[(2026, 9)]:
        row = base_row(record)
        row["site"] = rng.choice(site_variants[record.site_id])
        if rng.random() < 0.33:
            row["service_date"] = record.service_date.strftime("%m/%d/%Y")
        if record.program_id == "PANTRY":
            row["units"] = f"{record.units:g} lbs"
        sep_rows.append(row)
    sep = ExportSpec("Service Log Sep 2026.xlsx", "Service Log", STANDARD_HEADERS, FIELDS,
                     ["Riverbend Community Center", "Service Log Export: 08/29/2026 to 09/30/2026"],
                     ("Total Records:", "Total Units:"))
    controls[sep.file_name] = write_export(out_dir / sep.file_name, sep, sep_rows)

    # October: a new export version. Summary tab first, a new Referral Source column, program
    # names typed differently, some household sizes blank and six rows missing units.
    program_variants = {"PANTRY": ["Food Pantry", "food pantry"], "SWIM": ["Youth Swim Lessons", "Swim Lessons"],
                        "AFTERSCHOOL": ["After-School Club", "Afterschool"], "SENIOR": ["Senior Wellness", "Senior Fitness"]}
    oct_records = by_month[(2026, 10)]
    no_size = set(rng.sample(range(len(oct_records)), 20))
    no_units = set(rng.sample([i for i, r in enumerate(oct_records) if r.program_id == "PANTRY"], 6))
    oct_rows = []
    for i, record in enumerate(oct_records):
        row = base_row(record)
        row["program"] = rng.choice(program_variants[record.program_id])
        row["referral"] = rng.choice(("Walk-in", "Partner agency", "Website", "Word of mouth", None))
        if i in no_size:
            row["household_size"] = None
        if i in no_units:
            row["units"] = None
        oct_rows.append(row)
    oct_headers = STANDARD_HEADERS[:4] + ["Referral Source"] + STANDARD_HEADERS[4:]
    oct_order = FIELDS[:4] + ["referral"] + FIELDS[4:]
    october = ExportSpec("Service Log Oct 2026.xlsx", "Service Log", oct_headers, oct_order, standard_titles(10),
                         ("Total Records:", "Total Units:"), summary_sheet_first=True)
    controls[october.file_name] = write_export(out_dir / october.file_name, october, oct_rows)
    blanked_units = {oct_records[i].service_id for i in no_units}
    return controls, blanked_units


def write_targets(out_dir: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Targets"
    ws.append(["Month", "Program", "Households Target"])
    for year, month in MONTHS:
        for program, target in TARGETS.items():
            if program == "AFTERSCHOOL" and month in (6, 7):
                continue
            ws.append([date(year, month, 1), PROGRAM_NAMES[program], target])
    notes = wb.create_sheet("Notes")
    notes.append(["Month", "Program", "Site", "Note"])
    for month_start, program, site, text in NOTES:
        notes.append([month_start, PROGRAM_NAMES[program], SITE_NAMES[site], text])
    for sheet in wb.worksheets:
        for row in sheet.iter_rows(min_row=2):
            row[0].number_format = "mmm yyyy"
        sheet.column_dimensions["A"].width = 12
        sheet.column_dimensions["B"].width = 22
    notes.column_dimensions["D"].width = 90
    wb.properties.created = FIXED_TIMESTAMP
    wb.properties.modified = FIXED_TIMESTAMP
    wb.save(out_dir / "Program Targets FY27.xlsx")
    pin_workbook(out_dir / "Program Targets FY27.xlsx")


# ---------------------------------------------------------------- truth

def build_truth(records: list[Record], controls: dict, blanked_units: set[str]) -> dict:
    """Clean answers computed from the generator's own records, never from the messy files."""
    months: dict[str, dict] = {}
    for year, month in MONTHS:
        label = f"{year}-{month:02d}"
        in_month = [r for r in records if month_of(r) == (year, month)]
        by_program: dict[str, dict] = {}
        for program in PROGRAM_NAMES:
            subset = [r for r in in_month if r.program_id == program]
            by_site = {}
            for site in SITE_NAMES:
                rows = [r for r in subset if r.site_id == site]
                if rows:
                    by_site[site] = {"services": len(rows), "households": len({r.household_id for r in rows})}
            by_program[program] = {
                "services": len(subset),
                "households": len({r.household_id for r in subset}),
                "new_households": len({r.household_id for r in subset if r.first_visit}),
                "units": round(sum(r.units for r in subset if r.service_id not in blanked_units), 2),
                "target": TARGETS[program] if not (program == "AFTERSCHOOL" and month in (6, 7)) else None,
                "by_site": by_site,
            }
        months[label] = {
            "services": len(in_month),
            "households": len({r.household_id for r in in_month}),
            "new_households": len({r.household_id for r in in_month if r.first_visit}),
            "units": round(sum(r.units for r in in_month if r.service_id not in blanked_units), 2),
            "programs": by_program,
        }
    return {
        "note": "Generated by scripts/generate_exports.py from its own records. The cleaned exports must match these.",
        "total_services": len(records),
        "months": months,
        "controls": controls,
        "blanked_units": sorted(blanked_units),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=20261114)
    parser.add_argument("--out", default=str(EXPORTS_DIR))
    args = parser.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    records = generate_records(args.seed)
    controls, blanked_units = build_exports(records, out_dir, args.seed)
    write_targets(out_dir)
    truth = build_truth(records, controls, blanked_units)
    TRUTH_PATH.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(controls)} exports and the targets workbook to {out_dir}; {len(records)} services in the truth file")


if __name__ == "__main__":
    main()
