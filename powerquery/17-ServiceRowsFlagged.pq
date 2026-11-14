// Staging query (not loaded): ServiceRowsFlagged
let
    // 4. Parse the data rows. 5. Keep the first copy of each Service ID across files.
    Data = Table.SelectRows(ServiceLogRows, each [row_kind] = "data"),
    Parsed = Table.FromRecords(List.Transform(Table.ToRecords(Data), (r) => [
        service_id = fnAsText(r[service_id]),
        service_date = fnParseDate(r[service_date]),
        site_id = Record.FieldOrDefault(SiteAliases, fnNormText(r[site]), CleaningSettings[UnmappedId]),
        program_id = Record.FieldOrDefault(ProgramAliases, fnNormText(r[program]), CleaningSettings[UnmappedId]),
        household_id = fnAsText(r[household_id]),
        household_size = let N = fnParseNumber(r[household_size]) in if N = null then null else Int64.From(N),
        service_type = fnAsText(r[service_type]),
        units = fnParseNumber(r[units]),
        first_visit = if List.Contains(CleaningSettings[YesValues], fnNormText(r[first_visit])) then 1 else 0,
        source_file = r[source_file],
        file_order = r[file_order],
        row_number = r[row_number]
    ]), type table [service_id = text, service_date = date, site_id = text, program_id = text,
        household_id = text, household_size = nullable Int64.Type, service_type = text,
        units = nullable number, first_visit = Int64.Type, source_file = text,
        file_order = Int64.Type, row_number = Int64.Type]),
    Sorted = Table.Sort(Parsed, {{"file_order", Order.Ascending}, {"row_number", Order.Ascending}}),
    Indexed = Table.AddIndexColumn(Sorted, "load_index", 0, 1, Int64.Type),
    // A row with no Service ID cannot be matched, so it is kept and counted as needing a look.
    WithId = Table.SelectRows(Indexed, each [service_id] <> ""),
    FirstCopy = Table.Group(WithId, {"service_id"}, {{"keep_index", each List.Min([load_index]), Int64.Type}}),
    KeepIndex = Table.Buffer(Table.SelectColumns(FirstCopy, {"keep_index"})),
    // A flat join (hash match), not a nested one, so this stays fast as the months add up.
    Joined = Table.Join(Indexed, "load_index", KeepIndex, "keep_index", JoinKind.LeftOuter),
    Flagged = Table.AddColumn(Joined, "is_duplicate", each [service_id] <> "" and [keep_index] = null, type logical)
in
    Table.Buffer(Table.RemoveColumns(Flagged, {"keep_index"}))
