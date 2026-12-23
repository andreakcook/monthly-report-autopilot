# Architecture

A monthly program report for a three-site community center, built so the monthly work is checking, not building. This page covers the parts, how data moves and where each rule lives. Decisions and their trade-offs are in [docs/adr](adr/).

**What is in this repo and what runs where.** The cleaning rules, the generated Power Query M, the Power BI project (TMDL model and PBIR report), the sample exports, a Python copy of the cleaning used by the tests and the preview, and a deploy script. The M runs only inside Power BI: in the service after `publish_to_service.py`, or in Power BI Desktop on Windows. The tests prove the Python copy and the project are consistent; the deploy script's `verify` step proves the service's refreshed totals match the Python copy.

## Diagram

```mermaid
flowchart LR
    subgraph Staff["Each month, by people"]
        X[Export the Service Log<br/>from the program system]
        N[Add a line of context<br/>to the Notes sheet]
    end
    subgraph Folder["Shared folder (SharePoint)"]
        F1[[Service Log exports<br/>one .xlsx per month]]
        F2[[Program Targets workbook<br/>Targets + Notes sheets]]
    end
    subgraph PBI["Power BI service, scheduled refresh"]
        R[Rules from<br/>cleaning_rules.json]
        PQ[Power Query<br/>find header, map aliases,<br/>sort rows, parse, dedupe]
        A[(LoadAudit<br/>per-file tie-out)]
        M[(Star schema<br/>FactService, FactTarget,<br/>MonthlyNote, DimDate,<br/>DimSite, DimProgram)]
        P1[Page 1<br/>Monthly Summary]
        P2[Page 2<br/>What Changed and Why]
    end
    subgraph Repo["In this repo"]
        J[config/cleaning_rules.json]
        PY[Python copy of the cleaning<br/>tests + preview]
        D[publish_to_service.py<br/>deploy, refresh, verify, schedule]
    end
    X --> F1
    N --> F2
    F1 --> PQ
    F2 --> PQ
    R --> PQ
    PQ --> A
    PQ --> M
    M --> P1
    M --> P2
    A --> P1
    A --> P2
    J -- generates --> R
    J --> PY
    D -- TMDL + PBIR --> PBI
    D -- verify: same totals? --> PY
```

## How data moves

1. **Staff export** the month's Service Log from the program system and drop it in the shared folder, under whatever name the export gives it. Program leads add any context to the Notes sheet of the targets workbook.
2. **The scheduled refresh** lists every `.xlsx` in the folder whose name contains "servicelog" once spaces and punctuation are removed, skipping Office lock files.
3. **Each file is read** by `fnReadServiceLog`: it uses the first sheet with a recognizable header row (three or more known column names), maps every header through the alias list, and sorts each row below it into blank, footer or data.
4. **Values are parsed**: real dates or MM/DD/YYYY text, numbers or text such as "32 lbs", and sites and programs through their alias lists. Anything not on a list becomes `UNMAPPED` and is counted, never dropped.
5. **Duplicates are set aside.** Files are ordered by lower-case name, and the first copy of each Service ID is kept. A corrected re-send does not win over the original (see [ADR 3](adr/0003-every-file-ties-to-its-own-footer.md)); rows with no Service ID are kept and flagged.
6. **The load audit** writes one row per file: data rows, blank rows, duplicates, rows kept, and whether the file ties to its own footer totals.
7. **The report** reads the star schema. The report month is the latest month with data inside the month slicer.

## Where each rule lives

| Rule | Lives in | Checked by |
| --- | --- | --- |
| Column names, site and program spellings, footer labels, file name match | `config/cleaning_rules.json` | `test_the_m_carries_every_cleaning_rule`, the cleaning tests |
| How a file is read and parsed | `scripts/power_query.py` (M) and `scripts/clean_exports.py` (Python), step for step | the tie tests locally, `verify` in the service |
| Duplicate handling | first copy by file name order, then row order | `test_duplicates_are_exactly_the_resent_file_and_the_september_overlap` |
| What a measure means | `scripts/build_pbip.py` (DAX) and `scripts/report.py` (Python) | `test_report.py`, `verify` |
| Data source | two parameters, `SharePointSiteUrl` and `ExportFolderName` | `test_data_source_is_parameters_only` |

## Star schema

- **FactService**: one row per service delivered (service_id, service_date, site_id, program_id, household_id, household_size, service_type, units, first_visit, source_file).
- **FactTarget**: households target per program per month.
- **MonthlyNote**: program leads' notes per month, program and site.
- **LoadAudit**: one row per file read, with the tie-out.
- **DimDate**, **DimSite**, **DimProgram**: the dimensions. DimSite and DimProgram come from the same rules file, plus an `UNMAPPED` row so a new spelling shows up in the report instead of breaking a relationship.
