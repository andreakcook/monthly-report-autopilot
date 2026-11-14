# ADR 1: One rules file drives both the Power Query and the tests

**Status:** Accepted

**In short:** Chose to generate the Power Query M from a JSON rules file, and to read the same file in a Python copy of the cleaning, over writing the M by hand. Cost we accepted: the M has to be rebuilt by a script when a rule changes, and the Python copy has to follow the M step for step.

## Context

Monthly exports drift: a column gets renamed, a site gets typed a new way. In a hand-built query each of those means opening Power BI and editing a step. And Power Query cannot be run outside Power BI, so a hand-built query cannot be tested on its own.

## Decision

`config/cleaning_rules.json` holds every alias, footer label and file-name rule. `scripts/power_query.py` writes them into the M as records, and `scripts/clean_exports.py` follows the same steps in Python. A new column name is one line in the JSON.

## Consequences

- The tests can tie cleaned totals to the raw files on every push, with no Power BI needed.
- A test fails if the M is missing any alias in the rules file, or if the committed project differs from a fresh build.
- The Python copy is only useful while it matches the M. `publish_to_service.py --steps verify` compares the two on the service's real refresh, month by month and program by program.
