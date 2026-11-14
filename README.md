![Monthly Report Autopilot: what if the monthly report built itself, and your team just checked it?](docs/images/banner.png)

![CI](https://github.com/andreakcook/monthly-report-autopilot/actions/workflows/ci.yml/badge.svg) ![License: All rights reserved](https://img.shields.io/badge/license-all%20rights%20reserved-lightgrey.svg)

**What if the monthly report built itself, and your team just checked it?**

<!-- portfolio:glance -->
**At a glance**

**Try it live:** [Open the preview](https://andreakcook.github.io/monthly-report-autopilot/)  
**Stack:** Power BI · Power Query · DAX · SharePoint · Python  
**Tests:** 45 passing  
**More builds:** [andreakcook.github.io](https://andreakcook.github.io)
<!-- /portfolio:glance -->

Open `index.html` for a preview of both report pages. The real report runs in the Power BI service on sample data; see Status.

## The problem and how we found it

**The pain.** Every month someone spends days pulling spreadsheets together for the same report, and the exports never look quite the same twice.

**The discovery question that surfaces it.** "For one report your team builds every month, what does each number mean, where does it come from, and how long does it take to produce?"

**The answer, in one line.** Power Query pulls the monthly exports from one folder and cleans them the same way every time, Power BI refreshes on a schedule, and the person who used to build the report now checks it.

The longer version:

Program teams at community organizations report the same things every month: households served, services delivered, how each program did against its target, and what changed. The numbers come from an export that drifts over the year. A column gets renamed after a system update, a file gets sent twice, a date range overlaps, someone types a site name a new way. The person who builds the report absorbs all of it by hand, and the hours come out of the work they were hired for.

This repo answers that for the fictional **Riverbend Community Center** and four programs (Food Pantry, Youth Swim Lessons, After-School Club and Senior Wellness) at three sites. Six months of exports, each messy in its own way, go through one set of Power Query rules into a star schema and a two-page report. Wins come first. Every file is checked against its own totals, so the monthly review starts with one line: "Every file ties to its own export totals."

## How it works

![How it works: drop, clean, tie out, refresh, check](docs/images/loop.png)

1. **Drop.** Staff save the month's Service Log export to one SharePoint folder, under whatever name the export gives it. Program leads add a line of context to the Notes sheet of the targets workbook.
2. **Clean.** Power Query reads every Service Log in the folder. It finds the header row wherever it sits, maps renamed columns through an alias list, sets aside blank rows, reads the footer totals, parses dates and units stored as text, maps site and program spellings, and keeps the first copy of each Service ID. The rules live in one file, [`config/cleaning_rules.json`](config/cleaning_rules.json), and the M in [`powerquery/`](powerquery/) is generated from it.
3. **Tie out.** A load audit compares each file with its own footer: data rows, units, and rows kept or set aside as duplicates.
4. **Refresh.** The report refreshes on weekday mornings in the Power BI service. The source is a SharePoint folder, so no gateway is needed.
5. **Check.** Page 1 opens with how many programs met their target. Page 2 shows what changed by program and site, largest gain first, beside the program leads' notes and the load check.

## What you'll see

**In Power BI** (the live report in the Power BI service, refreshed from the sample exports in a SharePoint folder):

| | |
| --- | --- |
| ![Power BI, Monthly Summary: wins first, four cards, programs against target, households by site and month](docs/images/powerbi-01-monthly-summary.png) | ![Power BI, What Changed and Why: change by program and site, program leads' notes, per-file load check](docs/images/powerbi-02-what-changed.png) |
| **Monthly Summary.** The headline, the four cards, each program against its target, households by site, the month-by-month trend and the load check line. | **What Changed and Why.** The change by program, where it came from by site (largest gains first), the program leads' notes for the month, and every file against its own totals. |

**In the preview page** (`index.html`, the same figures with no Power BI needed):

| | |
| --- | --- |
| ![Monthly Summary: wins first, four cards, each program against its target](docs/images/01-monthly-summary.png) | ![What Changed and Why: change by program and site, notes, load check](docs/images/02-what-changed.png) |
| **Monthly Summary.** Three of four programs at or above their household target in October. Households, services, new households and pounds of food, each against September. | **What Changed and Why.** Households up 15%. The change by program and site, the program leads' notes beside it, and every file tied to its own totals. |

### Click path (3 minutes)

1. **Open `index.html`.** Read the headline: **3 of 4 programs at or above their household target in October 2026**. Food Pantry crossed its target (409 households against 380), Youth Swim Lessons started its fall session, and After-School Club held steady. Senior Wellness is building toward its target.
2. **Look at the cards.** 581 households served, up 75 from September. 61 new households, up 27.
3. **Open What Changed and Why.** The biggest gains are swim lessons at Lakeside (+32 households) and the pantry at Downtown (+28). The notes say why: Saturday pantry hours started October 3, and the fall swim session started October 6. Senior Wellness at North is down 12 because classes met at Lakeside during floor work, and Lakeside is up 10.
4. **Read the load check.** Seven files read. The re-sent August export is set aside in full (1,327 duplicates), and the September file's three days of August overlap (75 rows) are set aside too. Every file ties.
5. **Change the report month** to September. Every figure recomputes for September against August.

## Design decisions

- **One rules file for the Power Query and the tests.** A renamed column is one line in `cleaning_rules.json`, and a test fails if the M is missing any rule. Trade-off: the M is generated by a script, and the Python copy must follow it step for step. See [ADR 1](docs/adr/0001-one-rules-file-for-m-and-tests.md).
- **A SharePoint folder, named by two parameters.** Scheduled refresh needs no gateway, and moving the build to an organization's own files is a parameter change. Trade-off: one OAuth sign-in on the first refresh. See [ADR 2](docs/adr/0002-sharepoint-folder-and-parameters.md).
- **Every file ties to its own footer, on the report.** The review starts from one line instead of re-adding columns. Trade-off: an export with no footer shows as "check this file". See [ADR 3](docs/adr/0003-every-file-ties-to-its-own-footer.md).
- **Deployed through the API, then verified in the service.** No Windows step, and "it works" means the service's own refresh matched the tested figures. Trade-off: the workspace may need Fabric capacity (the free trial works). See [ADR 4](docs/adr/0004-deploy-without-desktop.md).
- **Wins first, and the why from people.** The data shows where a number moved; program leads say why, in their words. Trade-off: one more sheet to keep. See [ADR 5](docs/adr/0005-wins-first-and-the-why-from-people.md).

Architecture: [docs/architecture.md](docs/architecture.md) · Decision records: [docs/adr/](docs/adr/) · What is wrong with each sample file: [docs/messy-exports.md](docs/messy-exports.md) · Measure cards: [docs/measure-cards.md](docs/measure-cards.md)

## Before and after

About **6 h 45 min a month** by hand, about **1 h a month** after: an estimate for a fictional organization, not a measurement. The step-by-step basis is in [docs/before-after.md](docs/before-after.md). A real engagement replaces it with a short time study of the person who builds the report today.

## Try it yourself

Python 3.10 or later.

```bash
pip install -r requirements.txt
python3 scripts/build_all.py
python3 -m pytest -q
```

`build_all.py` regenerates the exports, cleans them, rebuilds the Power BI project and the Power Query files, and refreshes the preview data, stopping at the first step that fails. With the default seed every file comes out the same.

To put the report in the Power BI service from any machine, follow [docs/publish-runbook.md](docs/publish-runbook.md). In short:

```bash
az login --allow-no-subscriptions
python3 scripts/publish_to_service.py --workspace "Sample Reports" --site-url https://contoso.sharepoint.com/sites/Reports
```

For Power BI Desktop on Windows with a local folder instead:

```bash
python3 scripts/build_pbip.py --source folder --local-folder "C:/path/to/monthly-report-autopilot/sample-data/exports"
```

## Status

| Piece | Status |
| --- | --- |
| Sample exports and truth file | Done. Seven exports and a targets workbook; tests check each kind of mess is really there. |
| Cleaning rules and Python copy | Done. Every file ties to its footer; every month, program and site matches the truth file. |
| Power Query M and Power BI project (TMDL, PBIR) | Deployed to a Power BI service workspace from a Mac with `publish_to_service.py`, refreshed from a SharePoint folder, and verified: all 22 month and program figures and the load totals in the service match the Python copy exactly. Both pages render. Not opened in Power BI Desktop. |
| Scheduled refresh | On: weekdays at 6:00 AM Eastern, from `config/publish.json`. A refresh takes about four minutes. |
| Live Publish to web link | Not published. The demo tenant keeps Block Public Internet Access on, which Publish to web requires turning off, so the report is shown live while signed in and this preview is the public view. |
| HTML preview (`index.html`) | Done. Both pages render with no console errors. |
| Tests | Passing locally (`python3 -m pytest -q`). CI runs the same on every push. |

## Taking it to production

Sample data modeled on how real program and membership operations run. Riverbend Community Center, its households and every figure are invented. A rollout would add:

- The organization's real export, with its own column names added to the alias list, and a check that the first month ties
- Measure definitions, targets and owners agreed with program leads before anything is built
- The SharePoint folder in the organization's tenant, set through the two parameters
- Row-level security if program leads should see only their own program
- An alert to the report owner when a refresh fails or a file does not tie
- A privacy review before any household-level data reaches the model

## Where else this fits

Any team that rebuilds one report from monthly exports: food banks and pantries, YMCAs and community centers, parks and recreation departments, workforce programs, clinics reporting visits, and finance teams closing the month from system exports. Swap the alias list and the measures, and the rest of the build follows.

## What's in this repo

| Path | What it holds |
| --- | --- |
| `index.html` | Preview of both report pages, every month |
| `config/cleaning_rules.json` | The one source for column names, site and program spellings, footers and file matching |
| `config/publish.json` | Refresh schedule and, once published, the live link |
| `sample-data/exports/` | The seven messy exports and the targets workbook |
| `sample-data/truth.json` | Clean answers from the generator, for the tests |
| `sample-data/clean/` | The cleaned services and the load audit, from the Python copy |
| `powerquery/` | Every Power Query query as its own `.pq` file (generated) |
| `powerbi/MonthlyReportAutopilot/` | Power BI project: TMDL semantic model and two PBIR report pages (generated) |
| `scripts/` | Generator, cleaning, report measures, Power BI builder, preview builder, deploy script, `build_all.py` |
| `docs/` | Architecture, decision records, before and after, measure cards, messy exports, publish runbook |
| `tests/` | Messy exports, tie-outs, report figures, Power BI consistency, preview and copy-rule tests |

---

Built by Andrea K. Cook. All rights reserved, see [LICENSE](LICENSE).
