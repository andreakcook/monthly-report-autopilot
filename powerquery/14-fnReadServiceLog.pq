// Function: fnReadServiceLog
(content as binary, fileName as text, fileOrder as number) as table =>
let
    // 1. Use the first sheet that has a recognizable header row, wherever it sits.
    Book = Excel.Workbook(content, null, true),
    Sheets = Table.SelectRows(Book, each [Kind] = "Sheet"),
    Candidates = List.Transform(Table.ToRecords(Sheets), (s) =>
        let Rows = Table.ToRows(s[Data]) in [Name = s[Name], Rows = Rows, HeaderAt = fnFindHeader(Rows)]),
    Chosen = List.First(List.Select(Candidates, each [HeaderAt] <> null), null),
    Checked = if Chosen = null
        then error Error.Record("ExportFormatError", fileName & ": no sheet has a header row with enough known column names")
        else Chosen,
    // 2. Map each header through the alias list. Unknown columns map to null and are dropped.
    Columns = List.Transform(Checked[Rows]{Checked[HeaderAt]}, each Record.FieldOrDefault(HeaderAliases, fnNormText(_), null)),
    Body = List.Skip(Checked[Rows], Checked[HeaderAt] + 1),
    Numbered = List.Zip({List.Numbers(1, List.Count(Body)), Body}),
    // 3. Sort each row into blank, footer (the file's own control totals) or data.
    Classified = List.Transform(Numbered, (pair) =>
        let
            Raw = pair{1},
            Footer = if fnIsBlank(Raw) then null else fnFooterKind(Raw),
            Kind = if fnIsBlank(Raw) then "blank" else if Footer <> null then "footer_" & Footer else "data",
            Values = List.Transform(CleaningSettings[CanonicalColumns], (name) =>
                let P = List.PositionOf(Columns, name) in if P >= 0 and P < List.Count(Raw) then Raw{P} else null)
        in
            {fileName, fileOrder, Checked[Name], Checked[HeaderAt], pair{0}, Kind,
             if Footer <> null then fnFooterValue(Raw) else null} & Values),
    Result = Table.FromRows(Classified,
        {"source_file", "file_order", "sheet_used", "title_rows", "row_number", "row_kind", "footer_value"}
        & CleaningSettings[CanonicalColumns])
in
    Result
