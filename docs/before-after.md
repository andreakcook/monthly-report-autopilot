# Before and after: time per month

**This is an estimate for a fictional organization, not a measurement.** Each step's time is a judgment about one person doing it in Excel for four programs at three sites. A real engagement replaces these figures with a short time study of the person who builds the report today (the Sprint 1 "hours it takes today" measure).

## Before: the report is rebuilt by hand

| Step | Estimated time |
| --- | --- |
| Export the month, open it, delete title and footer rows, fix headers that changed | 30 min |
| Find and remove duplicates and rows from the wrong month | 45 min |
| Standardize site and program names, fix dates and units stored as text | 45 min |
| Rebuild the pivots: households, services, units by program and site | 1 h 30 min |
| Pull last month's file and work out what changed | 1 h |
| Ask program leads why, wait for answers, write them up | 1 h |
| Format the report and send it | 45 min |
| Re-check totals after a mistake turns up (a month in three, averaged) | 30 min |
| **Total** | **about 6 h 45 min a month** |

## After: the report refreshes, a person checks it

| Step | Estimated time |
| --- | --- |
| Export the month and drop it in the SharePoint folder | 10 min |
| Program leads add a line to the Notes sheet (spread across leads) | 15 min |
| Open the report after the scheduled refresh; read the load check | 5 min |
| Read both pages, confirm the wins and the changes make sense | 20 min |
| When a file does not tie or a row needs a look: add the alias, refresh | 10 min (averaged) |
| **Total** | **about 1 h a month** |

## What the difference buys

About 5 h 45 min a month, or roughly 69 hours a year, goes back to the person who built the report, under these estimates. The first build is a one-time cost, and each new export quirk is one line in `config/cleaning_rules.json`.
