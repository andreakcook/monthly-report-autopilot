// Staging query (not loaded): ExportFiles
let
    // Open the export folder directly: library, then each folder in the path. Listing only this
    // folder keeps refresh fast on a busy site. No gateway needed for scheduled refresh.
    Libraries = SharePoint.Contents(SharePointSiteUrl, [ApiVersion = 15]),
    Path = List.Select(Text.Split(ExportFolderName, "/"), each _ <> ""),
    Folder = List.Accumulate(Path, Libraries, (table, name) => table{[Name = name]}[Content]),
    FilesOnly = Table.SelectRows(Folder, each Value.Is([Content], type binary))
in
    FilesOnly
