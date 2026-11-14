#!/usr/bin/env python3
"""Write data/report-data.js for index.html: both report pages, every month, from the Python copy of the cleaning.

Usage:
  python3 scripts/build_preview.py
"""

from __future__ import annotations

import json
from datetime import date

from clean_exports import clean_folder
from report import build_report, month_start
from rules import ROOT

OUT = ROOT / "data" / "report-data.js"


def build() -> dict:
    rows, audits = clean_folder()
    months = sorted({month_start(r.service_date) for r in rows})
    reports = {}
    for month in months[1:]:  # the first month has no prior month to compare with
        report = build_report(rows, month)
        reports[month.isoformat()] = report
    audit = [{"source_file": a.source_file, "sheet_used": a.sheet_used, "title_rows": a.title_rows,
              "blank_rows": a.blank_rows, "data_rows": a.data_rows, "duplicate_rows": a.duplicate_rows,
              "kept_rows": a.kept_rows, "control_records": a.control_records, "missing_units_rows": a.missing_units_rows, "missing_id_rows": a.missing_id_rows,
              "unmapped_rows": a.unmapped_rows, "ties": a.ties} for a in audits]
    live = json.loads((ROOT / "config" / "publish.json").read_text(encoding="utf-8")).get("publish_to_web_url")
    return {"live_url": live, "latest": months[-1].isoformat(), "months": [m.isoformat() for m in months[1:]],
            "reports": reports, "audit": audit, "kept_total": len(rows)}


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(build(), indent=1, default=lambda v: v.isoformat() if isinstance(v, date) else str(v))
    OUT.write_text(f"window.REPORT = {payload};\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
