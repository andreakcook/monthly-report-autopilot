#!/usr/bin/env python3
"""The Python copy of the Power Query cleaning, used by the tests and the preview.

It follows the same steps, in the same order, from the same config/cleaning_rules.json as the M
in powerquery/. The Power BI service runs the M; scripts/publish_to_service.py --verify then
checks the service's totals against this copy, so the two are proven to agree on real refreshes.

Steps for each Service Log file:
  1. Pick the first sheet that has a recognizable header row (at least N known column names).
  2. Skip everything above the header. Map every header through the alias list; drop unknown columns.
  3. Sort each row below the header into blank, footer (control totals) or data.
  4. Parse dates (real dates or MM/DD/YYYY text), units (numbers or text like "32 lbs"),
     sites and programs (through their alias lists), and the first-visit flag.
Then across files:
  5. Order files by lower-case name and rows by position, and keep the first copy of each Service ID.
  6. Write a load audit: per file, rows of each kind, duplicates removed, rows kept, and whether
     the file ties to its own footer totals.

Usage:
  python3 scripts/clean_exports.py [--exports sample-data/exports] [--out sample-data/clean]
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook

from rules import EXPORTS_DIR, ROOT, alias_lookup, canonical_columns, compact_name, header_lookup, load_rules, norm_text

CLEAN_DIR = ROOT / "sample-data" / "clean"


class ExportFormatError(ValueError):
    """A file matched the Service Log name pattern but has no recognizable header row."""


@dataclass
class FileAudit:
    source_file: str
    sheet_used: str
    title_rows: int = 0
    blank_rows: int = 0
    footer_rows: int = 0
    data_rows: int = 0
    control_records: float | None = None
    control_units: float | None = None
    raw_units: float = 0.0
    duplicate_rows: int = 0
    kept_rows: int = 0
    kept_units: float = 0.0
    unmapped_rows: int = 0
    missing_units_rows: int = 0
    missing_id_rows: int = 0

    @property
    def ties(self) -> bool:
        """The file's data rows and units match its own footer, and every data row is kept or a counted duplicate."""
        return (self.control_records is not None and self.control_units is not None
                and self.data_rows == self.control_records
                and abs(self.raw_units - self.control_units) < 0.01
                and self.kept_rows + self.duplicate_rows == self.data_rows)


@dataclass
class Row:
    source_file: str
    file_order: int
    row_number: int
    service_id: str
    service_date: date | None
    site_id: str
    program_id: str
    household_id: str
    household_size: int | None
    service_type: str
    units: float | None
    first_visit: bool
    is_duplicate: bool = field(default=False)


# ---------------------------------------------------------------- per-value parsing

def parse_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):  # an Excel date serial number, as Power Query can see it
        return (datetime(1899, 12, 30) + timedelta(days=float(value))).date()
    text = str(value).strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognized date: {value!r}")


def parse_number(value: object) -> float | None:
    """Numbers stay numbers. Text keeps digits, the decimal point and a minus sign, so '32.5 lbs' is 32.5
    and '-5' is -5. Accounting style '(5)' is also -5."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    kept = "".join(ch for ch in text if ch.isdigit() or ch in ".-")
    if kept in ("", "-", ".", "-."):
        return None
    number = float(kept)
    return -abs(number) if text.startswith("(") and text.endswith(")") else number


def as_text(value: object) -> str:
    """Trimmed text; a blank cell is an empty string, never the word 'None'."""
    return "" if value is None else str(value).strip()


def is_blank(row: tuple) -> bool:
    return all(v is None or str(v).strip() == "" for v in row)


# ---------------------------------------------------------------- one file

def find_header(rows: list[tuple], headers: dict[str, str], minimum: int) -> int | None:
    for index, row in enumerate(rows):
        if sum(1 for v in row if norm_text(v) in headers) >= minimum:
            return index
    return None


def footer_kind(row: tuple, markers: dict[str, list[str]]) -> str | None:
    first = norm_text(row[0]) if row else ""
    for kind, labels in markers.items():
        if any(first.startswith(norm_text(label)) for label in labels):
            return kind
    return None


def footer_value(row: tuple) -> float | None:
    for value in row[1:]:
        number = parse_number(value) if value is not None else None
        if number is not None:
            return number
    return None


def read_file(path: Path, file_order: int, rules: dict) -> tuple[list[Row], FileAudit]:
    headers = header_lookup(rules)
    sites = alias_lookup(rules["sites"], "site_id")
    programs = alias_lookup(rules["programs"], "program_id")
    yes = {norm_text(v) for v in rules["yes_values"]}
    unmapped = rules["unmapped_id"]

    workbook = load_workbook(path, read_only=True, data_only=True)
    chosen = None
    for sheet in workbook.worksheets:
        rows = [tuple(r) for r in sheet.iter_rows(values_only=True)]
        position = find_header(rows, headers, rules["header_min_matches"])
        if position is not None:
            chosen = (sheet.title, rows, position)
            break
    workbook.close()
    if chosen is None:
        raise ExportFormatError(f"{path.name}: no sheet has a header row with {rules['header_min_matches']} known column names")
    sheet_name, rows, header_at = chosen
    audit = FileAudit(source_file=path.name, sheet_used=sheet_name, title_rows=header_at)

    columns = [headers.get(norm_text(v)) for v in rows[header_at]]
    out: list[Row] = []
    for offset, raw in enumerate(rows[header_at + 1:], start=1):
        if is_blank(raw):
            audit.blank_rows += 1
            continue
        kind = footer_kind(raw, rules["footer_markers"])
        if kind:
            audit.footer_rows += 1
            value = footer_value(raw)
            if kind == "records":
                audit.control_records = value
            else:
                audit.control_units = value
            continue
        # When two headers map to the same column, the first one wins (same as List.PositionOf in M).
        record = {name: raw[columns.index(name)] if name in columns and columns.index(name) < len(raw) else None
                  for name in canonical_columns(rules)}
        audit.data_rows += 1
        site_id = sites.get(norm_text(record["site"]), unmapped)
        program_id = programs.get(norm_text(record["program"]), unmapped)
        units = parse_number(record["units"])
        size = parse_number(record["household_size"])
        audit.raw_units += units or 0.0
        if unmapped in (site_id, program_id):
            audit.unmapped_rows += 1
        if units is None:
            audit.missing_units_rows += 1
        if as_text(record["service_id"]) == "":
            audit.missing_id_rows += 1
        out.append(Row(
            source_file=path.name, file_order=file_order, row_number=offset,
            service_id=as_text(record["service_id"]), service_date=parse_date(record["service_date"]),
            site_id=site_id, program_id=program_id, household_id=as_text(record["household_id"]),
            household_size=int(size) if size is not None else None,
            service_type=as_text(record["service_type"]), units=units,
            first_visit=norm_text(record["first_visit"]) in yes))
    audit.raw_units = round(audit.raw_units, 2)
    return out, audit


# ---------------------------------------------------------------- all files

def service_log_files(folder: Path, rules: dict) -> list[Path]:
    spec = rules["files"]
    files = [p for p in folder.iterdir()
             if p.is_file() and p.name.lower().endswith(spec["extension"])
             and not p.name.startswith(spec["skip_prefix"])
             and spec["service_log_match"] in compact_name(p.name)]
    return sorted(files, key=lambda p: p.name.lower())


def clean_folder(folder: Path = EXPORTS_DIR) -> tuple[list[Row], list[FileAudit]]:
    rules = load_rules()
    all_rows: list[Row] = []
    audits: list[FileAudit] = []
    for order, path in enumerate(service_log_files(folder, rules), start=1):
        rows, audit = read_file(path, order, rules)
        all_rows += rows
        audits.append(audit)
    seen: set[str] = set()
    by_file = {a.source_file: a for a in audits}
    for row in sorted(all_rows, key=lambda r: (r.file_order, r.row_number)):
        audit = by_file[row.source_file]
        # A row with no Service ID cannot be matched, so it is kept and counted as needing a look.
        if row.service_id and row.service_id in seen:
            row.is_duplicate = True
            audit.duplicate_rows += 1
        else:
            seen.add(row.service_id)
            audit.kept_rows += 1
            audit.kept_units += row.units or 0.0
    for audit in audits:
        audit.kept_units = round(audit.kept_units, 2)
    return [r for r in all_rows if not r.is_duplicate], audits


def read_targets(folder: Path = EXPORTS_DIR) -> tuple[list[dict], list[dict]]:
    rules = load_rules()
    programs = alias_lookup(rules["programs"], "program_id")
    sites = alias_lookup(rules["sites"], "site_id")
    spec = rules["files"]
    matches = sorted((p for p in folder.iterdir() if spec["targets_match"] in compact_name(p.name)
                      and p.name.lower().endswith(spec["extension"]) and not p.name.startswith(spec["skip_prefix"])),
                     key=lambda p: p.name.lower())
    if not matches:
        raise ExportFormatError("no targets workbook found (a file named like 'Program Targets FY27.xlsx')")
    targets, notes = [], []
    for path in matches:  # one workbook per fiscal year is fine; they are combined
        workbook = load_workbook(path, read_only=True, data_only=True)
        targets += [{"month_start": parse_date(m), "program_id": programs.get(norm_text(p), rules["unmapped_id"]),
                     "households_target": int(t)}
                    for m, p, t in list(workbook["Targets"].iter_rows(values_only=True))[1:] if m is not None]
        notes += [{"month_start": parse_date(m), "program_id": programs.get(norm_text(p), rules["unmapped_id"]),
                   "site_id": sites.get(norm_text(s), rules["unmapped_id"]), "note": as_text(n)}
                  for m, p, s, n in list(workbook["Notes"].iter_rows(values_only=True))[1:] if m is not None]
        workbook.close()
    return targets, notes


def write_outputs(rows: list[Row], audits: list[FileAudit], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = ["service_id", "service_date", "site_id", "program_id", "household_id", "household_size",
              "service_type", "units", "first_visit", "source_file"]
    with (out_dir / "fact_service.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        for r in sorted(rows, key=lambda r: r.service_id):
            writer.writerow([r.service_id, r.service_date.isoformat(), r.site_id, r.program_id, r.household_id,
                             "" if r.household_size is None else r.household_size, r.service_type,
                             "" if r.units is None else f"{r.units:g}", int(r.first_visit), r.source_file])
    audit_fields = ["source_file", "sheet_used", "title_rows", "blank_rows", "footer_rows", "data_rows",
                    "control_records", "control_units", "raw_units", "duplicate_rows", "kept_rows", "kept_units",
                    "unmapped_rows", "missing_units_rows", "missing_id_rows", "ties"]
    with (out_dir / "load_audit.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(audit_fields)
        for a in audits:
            writer.writerow([getattr(a, f) if f != "ties" else int(a.ties) for f in audit_fields])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--exports", default=str(EXPORTS_DIR))
    parser.add_argument("--out", default=str(CLEAN_DIR))
    args = parser.parse_args()
    rows, audits = clean_folder(Path(args.exports))
    write_outputs(rows, audits, Path(args.out))
    for a in audits:
        print(f"{'ties ' if a.ties else 'CHECK'} {a.source_file}: {a.data_rows} data rows, {a.duplicate_rows} duplicates, "
              f"{a.kept_rows} kept, control {a.control_records:g}")
    print(f"{len(rows)} services kept from {len(audits)} files")
    if not all(a.ties for a in audits):
        raise SystemExit("At least one file does not tie to its own totals. See load_audit.csv.")


if __name__ == "__main__":
    main()
