# Publish runbook

How the sample report gets to a live Publish to web link. Steps marked **(person)** need someone signed in to the tenant; the rest are one command.

## Before you start (person, one time)

1. **Publish to web is allowed.** Power BI service > Settings (gear) > Admin portal > Tenant settings > Export and sharing settings > **Publish to web** > Enabled > Apply. Needs a Fabric or Power BI administrator. Changes can take up to 15 minutes to apply. If the tenant has **Block Public Internet Access** on (Tenant settings > Advanced networking), Publish to web cannot create new embed codes until that is turned off. That is a security decision for the tenant owner, not a step to take for a demo by default.
2. **A workspace exists.** Workspaces > + New workspace. If the deploy step reports a capacity error: profile picture > **Free trial**, then the workspace's Settings > License info > Edit > **Trial**.
3. **The sample files are in SharePoint.** Upload the eight files in `sample-data/exports/` to one folder in a document library, for example `Shared Documents/Monthly Report Autopilot Sample`. Pass that whole path, library included, as `--folder-name`.
4. **Signed in on this machine.** `az login --allow-no-subscriptions` with the same account.

## Deploy, refresh, verify, schedule

```bash
python3 scripts/publish_to_service.py --workspace "Sample Reports" --site-url https://contoso.sharepoint.com/sites/Reports --folder-name "Shared Documents/Monthly Report Autopilot Sample"
```

The first run stops at **refresh** with a message about credentials, because a new data source has never been signed in. **(Person)** Open the workspace > the semantic model's ... menu > Settings > Data source credentials > Edit credentials > OAuth2 > Sign in. Then finish:

```bash
python3 scripts/publish_to_service.py --steps refresh verify schedule
```

`verify` passes only when every month and program in the service matches the Python copy exactly.

## Publish to web (person)

Open the report > File > Embed report > **Publish to web (public)** > Create embed code > Publish. Copy the link (not the iframe), paste it into `config/publish.json` as `publish_to_web_url`, then run `python3 scripts/build_preview.py` so the preview links to it.

Publish to web makes the report public to anyone with the link. Only sample data goes there.

## What the first real deployment taught (2026-11-14)

- **Excel dates can arrive as serial numbers.** Power Query read some real date cells as numbers, and the first verify caught two thirds of the rows without a month. `fnParseDate` now reads dates, date-times and serial numbers alike; text is the only thing parsed by hand.
- **Open the folder; do not list the site.** `SharePoint.Files` listed all 2,000+ files on the site for every loaded table. `SharePoint.Contents` opens the one folder.
- **Count once.** The load check used to re-read every file once per file, and duplicates were found with a nested join. Both are now single passes; a refresh takes about four minutes instead of over thirty.
- **The service checks the report files strictly.** `report.json` needs `layoutOptimization`.
- **Python from python.org on macOS** needs `certifi` for HTTPS (in requirements.txt).
- **Two Microsoft accounts on one email** confuse `az login`. Use `az account clear`, then `az login --tenant <tenant id> --allow-no-subscriptions --use-device-code`.
