// Loaded table: LoadAudit
let
    // 6. One row per file: what was read, what was set aside, and whether it ties to the file's own footer.
    // Two group-bys over tables already read, so each file is read once, not once per file.
    Unmapped = CleaningSettings[UnmappedId],
    RowKinds = Table.Group(ServiceLogRows, {"source_file", "file_order", "sheet_used", "title_rows"}, {
        {"blank_rows", each List.Count(List.Select([row_kind], (k) => k = "blank")), Int64.Type},
        {"footer_rows", each List.Count(List.Select([row_kind], (k) => Text.StartsWith(k, "footer_"))), Int64.Type},
        {"control_records", each List.Last(Table.SelectRows(_, (r) => r[row_kind] = "footer_records")[footer_value], null), type nullable number},
        {"control_units", each List.Last(Table.SelectRows(_, (r) => r[row_kind] = "footer_units")[footer_value], null), type nullable number}}),
    DataCounts = Table.Group(ServiceRowsFlagged, {"source_file"}, {
        {"data_rows", each Table.RowCount(_), Int64.Type},
        {"raw_units", each Number.Round(List.Sum(List.RemoveNulls([units])) ?? 0, 2), type number},
        {"duplicate_rows", each List.Count(List.Select([is_duplicate], (d) => d)), Int64.Type},
        {"kept_rows", each List.Count(List.Select([is_duplicate], (d) => not d)), Int64.Type},
        {"kept_units", each Number.Round(List.Sum(List.RemoveNulls(Table.SelectRows(_, (r) => not r[is_duplicate])[units])) ?? 0, 2), type number},
        {"unmapped_rows", each Table.RowCount(Table.SelectRows(_, (r) => r[site_id] = Unmapped or r[program_id] = Unmapped)), Int64.Type},
        {"missing_units_rows", each List.Count(List.Select([units], (u) => u = null)), Int64.Type},
        {"missing_id_rows", each List.Count(List.Select([service_id], (i) => i = "")), Int64.Type}}),
    Joined = Table.NestedJoin(RowKinds, {"source_file"}, DataCounts, {"source_file"}, "Data", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Joined, "Data", {"data_rows", "raw_units", "duplicate_rows", "kept_rows",
        "kept_units", "unmapped_rows", "missing_units_rows", "missing_id_rows"}),
    ZeroFilled = Table.ReplaceValue(Expanded, null, 0, Replacer.ReplaceValue, {"data_rows", "raw_units",
        "duplicate_rows", "kept_rows", "kept_units", "unmapped_rows", "missing_units_rows", "missing_id_rows"}),
    Ordered = Table.SelectColumns(ZeroFilled, {"source_file", "file_order", "sheet_used", "title_rows", "blank_rows",
        "footer_rows", "data_rows", "control_records", "control_units", "raw_units", "duplicate_rows", "kept_rows",
        "kept_units", "unmapped_rows", "missing_units_rows", "missing_id_rows"}),
    Ties = Table.AddColumn(Ordered, "ties", each
        if [control_records] <> null and [control_units] <> null
            and [data_rows] = [control_records]
            and Number.Abs([raw_units] - [control_units]) < 0.01
            and [kept_rows] + [duplicate_rows] = [data_rows]
        then 1 else 0, Int64.Type),
    Typed = Table.TransformColumnTypes(Ties, {{"source_file", type text}, {"file_order", Int64.Type},
        {"sheet_used", type text}, {"title_rows", Int64.Type}, {"blank_rows", Int64.Type}, {"footer_rows", Int64.Type},
        {"data_rows", Int64.Type}, {"control_records", type number}, {"control_units", type number},
        {"raw_units", type number}, {"duplicate_rows", Int64.Type}, {"kept_rows", Int64.Type},
        {"kept_units", type number}, {"unmapped_rows", Int64.Type}, {"missing_units_rows", Int64.Type},
        {"missing_id_rows", Int64.Type}})
in
    Typed
