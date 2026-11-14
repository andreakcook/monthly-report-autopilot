# ADR 4: Deploy the generated project through the API, then verify it there

**Status:** Accepted

**In short:** Chose to send the TMDL model and PBIR report to the Power BI service through the Fabric REST API, and to verify the refreshed totals against the Python copy, over opening the project in Power BI Desktop to publish it. Cost we accepted: the workspace may need Fabric capacity (the free trial works), and Publish to web is still one click by hand.

## Context

Power BI Desktop runs on Windows only. Publishing from Desktop also leaves no record of whether the published numbers match anything.

## Decision

`scripts/publish_to_service.py` builds the project for a given SharePoint site, creates or updates the semantic model and report, starts a refresh, runs a DAX query for every month and program, and compares the answer with the Python copy. It then turns on the refresh schedule in `config/publish.json`. Sign-in comes from the Azure CLI; no secret is stored.

## Consequences

- The build can be published from a Mac.
- "It works" means the service's own refresh produced the same figures the tests check.
- Publish to web has no API. It stays a deliberate click by a person, which is the right place for a public link.
