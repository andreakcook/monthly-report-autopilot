#!/usr/bin/env python3
"""Rebuild everything in order: exports, cleaned data, Power BI project and Power Query files, preview data.

Usage:
  python3 scripts/build_all.py
  python3 scripts/build_all.py --site-url https://contoso.sharepoint.com/sites/Reports --folder-name "Monthly Exports"
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent


def run(script: str, *args: str) -> None:
    print(f"\n> {script} {' '.join(args)}".rstrip(), flush=True)
    completed = subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=SCRIPTS.parent, check=False)
    if completed.returncode != 0:
        raise SystemExit(f"FAILED: {script} exited with {completed.returncode}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild the Monthly Report Autopilot from scratch.")
    parser.add_argument("--site-url", help="SharePoint site written into the SharePointSiteUrl parameter")
    parser.add_argument("--folder-name", help="Folder written into the ExportFolderName parameter")
    args = parser.parse_args()
    pbip_args = [*(["--site-url", args.site_url] if args.site_url else []),
                 *(["--folder-name", args.folder_name] if args.folder_name else [])]
    run("generate_exports.py")
    run("clean_exports.py")
    run("build_pbip.py", *pbip_args)
    run("build_preview.py")
    print("\nAll steps passed.")


if __name__ == "__main__":
    main()
