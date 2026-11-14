// Staging query (not loaded): TargetsWorkbook
let
    // Every targets workbook in the folder (one per fiscal year is fine), read as workbooks.
    Files = Table.SelectRows(ExportFiles, each
        Text.Contains(fnCompactName([Name]), CleaningSettings[TargetsMatch])
        and Text.EndsWith(Text.Lower([Name]), CleaningSettings[Extension])
        and not Text.StartsWith([Name], CleaningSettings[SkipPrefix])),
    Checked = if Table.RowCount(Files) = 0
        then error Error.Record("ExportFormatError", "No targets workbook found (a file named like Program Targets FY27.xlsx)")
        else Files
in
    List.Transform(Checked[Content], each Excel.Workbook(_, true, true))
