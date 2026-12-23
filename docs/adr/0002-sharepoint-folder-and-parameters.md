# ADR 2: A SharePoint folder as the source, set by two parameters

**Status:** Accepted

**In short:** Chose a SharePoint document folder, named by two parameters, over a local folder or a database. Cost we accepted: the first refresh needs one OAuth sign-in on the data source, and the folder path must include the library name (for example "Shared Documents/Monthly Exports"). The query opens that folder directly instead of listing the whole site: on a site with 2,000 files, listing everything made the first refresh take many minutes.

## Context

The organizations this is for already have Microsoft 365 and Excel. Their monthly exports land in email or a shared drive. A local folder works in Power BI Desktop, but a scheduled refresh of a local folder needs an on-premises data gateway on an always-on machine.

## Decision

The report reads every file in one SharePoint folder. The site and folder are the parameters `SharePointSiteUrl` and `ExportFolderName`. Staff drop the month's export there; nothing else changes. A `--source folder` build swaps in `Folder.Files` for Desktop use.

## Consequences

- Scheduled refresh runs in the service with no gateway.
- Moving the solution to an organization's own tenant is a parameter change in the service (Settings > Parameters), matching the "start from the standard" rule: sample data on our side, same columns and names as the real export.
- File names do not matter beyond containing "Service Log" in some form, so nobody has to rename an export.
