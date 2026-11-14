// Loaded table: MonthlyNote
let
    Sheet = Table.Combine(List.Transform(TargetsWorkbook, each _{[Item = "Notes", Kind = "Sheet"]}[Data])),
    Filled = Table.SelectRows(Sheet, each [Month] <> null),
    Rows = List.Transform(Table.ToRecords(Filled), (r) => [
        month_start = fnParseDate(r[Month]),
        program_id = Record.FieldOrDefault(ProgramAliases, fnNormText(r[Program]), CleaningSettings[UnmappedId]),
        site_id = Record.FieldOrDefault(SiteAliases, fnNormText(r[Site]), CleaningSettings[UnmappedId]),
        note = fnAsText(r[Note])
    ])
in
    Table.FromRecords(Rows, type table [month_start = date, program_id = text, site_id = text, note = text])
