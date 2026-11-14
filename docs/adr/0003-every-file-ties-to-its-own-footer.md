# ADR 3: Every file ties to its own footer, and the report says so

**Status:** Accepted

**In short:** Chose to read each export's own control totals (record count and unit total) and show a per-file tie-out on the report, over trusting the cleaned rows. Cost we accepted: a file without a footer cannot tie, and shows as "check this file".

## Context

The point of automating a monthly report is that a person checks it instead of building it. Checking needs something to check against. Most exports print a record count and a total at the bottom; the hand process usually compares to them by eye, if at all.

## Decision

Footer rows are recognized by their labels (from the rules file) and kept as control totals. A file ties when its data rows equal the footer count, its units equal the footer total, and every data row is either kept or counted as a duplicate. Page 1 shows one line ("Every file ties to its own export totals"), and page 2 shows the per-file table.

## Consequences

- The monthly review starts with one line, not with re-adding columns.
- Duplicates are visible as a count per file (the re-sent August file, the September overlap), not silently removed.
- Rows with a site or program that is not on an alias list, with no units, or with no Service ID are counted as "rows needing a look" instead of being dropped. A row with no Service ID cannot be matched to anything, so it is kept, never treated as a duplicate.
- When the same Service ID appears twice, the copy from the file that sorts first by lower-case name is kept. That rule is simple and repeatable, but it does not prefer a corrected re-send: if an export is re-sent with changed values, remove the older file from the folder. A rollout should agree this rule with the report owner.
- Units keep their sign: a correction written as -5 or (5) counts as minus five.
