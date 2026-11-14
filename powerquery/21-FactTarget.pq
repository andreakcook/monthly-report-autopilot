// Loaded table: FactTarget
let
    Sheet = Table.Combine(List.Transform(TargetsWorkbook, each _{[Item = "Targets", Kind = "Sheet"]}[Data])),
    Filled = Table.SelectRows(Sheet, each [Month] <> null),
    Rows = List.Transform(Table.ToRecords(Filled), (r) => [
        month_start = fnParseDate(r[Month]),
        program_id = Record.FieldOrDefault(ProgramAliases, fnNormText(r[Program]), CleaningSettings[UnmappedId]),
        households_target = Int64.From(r[Households Target])
    ])
in
    Table.FromRecords(Rows, type table [month_start = date, program_id = text, households_target = Int64.Type])
