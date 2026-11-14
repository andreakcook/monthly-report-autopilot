"""The Power Query M for the report, generated from config/cleaning_rules.json.

Every query is returned as (name, kind, M text). build_pbip.py writes them into the semantic
model (shared expressions and table partitions) and into powerquery/*.pq so a reader can see each
query on its own. The data source is two parameters, so moving the build to an organization's own
files is a parameter change in the Power BI service, not a rebuild.

Two source modes:
  sharepoint  SharePoint.Contents on a site, opened straight to one folder. Refreshes in the service with no gateway.
  folder      Folder.Files on a local or network folder, for Power BI Desktop.
"""

from __future__ import annotations

from rules import canonical_columns, norm_text

DEFAULT_SITE_URL = "https://contoso.sharepoint.com/sites/ProgramReporting"
DEFAULT_FOLDER_NAME = "Shared Documents/Monthly Report Autopilot Sample"
DEFAULT_LOCAL_FOLDER = "C:/Reports/Monthly Exports"


def m_text(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def m_list(values: list[str]) -> str:
    return "{" + ", ".join(m_text(v) for v in values) + "}"


def m_record(pairs: dict[str, str]) -> str:
    return "[\n" + ",\n".join(f"    #{m_text(k)} = {m_text(v)}" for k, v in pairs.items()) + "\n]"


def header_aliases_m(rules: dict) -> str:
    pairs: dict[str, str] = {}
    for canonical, aliases in rules["header_aliases"].items():
        for alias in [canonical, *aliases]:
            pairs[norm_text(alias)] = canonical
    return m_record(pairs)


def item_aliases_m(items: list[dict], id_field: str) -> str:
    return m_record({norm_text(alias): item[id_field] for item in items for alias in item["aliases"]})


def settings_m(rules: dict) -> str:
    files = rules["files"]
    return "\n".join([
        "[",
        f"    ServiceLogMatch = {m_text(files['service_log_match'])},",
        f"    TargetsMatch = {m_text(files['targets_match'])},",
        f"    Extension = {m_text(files['extension'])},",
        f"    SkipPrefix = {m_text(files['skip_prefix'])},",
        f"    HeaderMinMatches = {rules['header_min_matches']},",
        f"    FooterRecords = {m_list([norm_text(x) for x in rules['footer_markers']['records']])},",
        f"    FooterUnits = {m_list([norm_text(x) for x in rules['footer_markers']['units']])},",
        f"    YesValues = {m_list([norm_text(x) for x in rules['yes_values']])},",
        f"    UnmappedId = {m_text(rules['unmapped_id'])},",
        f"    CanonicalColumns = {m_list(canonical_columns(rules))}",
        "]",
    ])


def dimension_m(items: list[dict], id_field: str, name_field: str, rules: dict) -> str:
    rows = [f"        {{{m_text(i[id_field])}, {m_text(i[name_field])}, {i['sort_order']}"
            + (f", {m_text(i['unit_label'])}" if "unit_label" in i else "") + "}"
            for i in sorted(items, key=lambda x: x["sort_order"])]
    extra = ", " + m_text("") if "unit_label" in items[0] else ""
    rows.append(f"        {{{m_text(rules['unmapped_id'])}, {m_text(rules['unmapped_name'])}, 99{extra}}}")
    columns = f"{id_field} = text, {name_field} = text, sort_order = Int64.Type" + (", unit_label = text" if extra else "")
    return "\n".join([f"#table(type table [{columns}], {{", ",\n".join(rows), "})"])


FN_NORM_TEXT = """(value as any) as text =>
let
    AsText = if value = null then "" else Text.Lower(Text.Trim(Text.From(value, "en-US"))),
    Parts = Text.SplitAny(AsText, " _-?#:./()"),
    Kept = List.Select(Parts, each _ <> "")
in
    Text.Combine(Kept, " ")"""

FN_COMPACT_NAME = """(name as text) as text =>
    Text.Select(Text.Lower(name), {"a".."z", "0".."9"})"""

FN_PARSE_NUMBER = """(value as any) as nullable number =>
    if value = null then null
    else if Value.Is(value, type number) then value
    else
        let
            T = Text.Trim(Text.From(value, "en-US")),
            Kept = Text.Select(T, {"0".."9", ".", "-"}),
            Number = if List.Contains({"", "-", ".", "-."}, Kept) then null else Number.FromText(Kept, "en-US"),
            Bracketed = Text.StartsWith(T, "(") and Text.EndsWith(T, ")")
        in
            if Number = null then null else if Bracketed then -Number.Abs(Number) else Number"""

FN_AS_TEXT = """(value as any) as text =>
    if value = null then "" else Text.Trim(Text.From(value, "en-US"))"""

FN_PARSE_DATE = """(value as any) as nullable date =>
    // Excel can hand back a real date, a date-time, or the date's serial number; Date.From reads all three.
    // Only text needs parsing.
    if value = null then null
    else if not Value.Is(value, type text) then Date.From(value)
    else
        let
            T = Text.Trim(Text.From(value, "en-US")),
            Parts = Text.Split(T, "/"),
            Year = if List.Count(Parts) = 3 then Number.FromText(Parts{2}) else null
        in
            if T = "" then null
            else if List.Count(Parts) = 3 then
                #date(if Year < 100 then 2000 + Year else Year, Number.FromText(Parts{0}), Number.FromText(Parts{1}))
            else Date.FromText(T, [Format = "yyyy-MM-dd", Culture = "en-US"])"""

FN_IS_BLANK = """(row as list) as logical =>
    List.AllTrue(List.Transform(row, each _ = null or Text.Trim(Text.From(_, "en-US")) = ""))"""

FN_FIND_HEADER = """(rows as list) as nullable number =>
let
    Counts = List.Transform(rows, (row) => List.Count(List.Select(row, each Record.HasFields(HeaderAliases, fnNormText(_))))),
    Position = List.PositionOf(List.Transform(Counts, each _ >= CleaningSettings[HeaderMinMatches]), true)
in
    if Position < 0 then null else Position"""

FN_FOOTER_KIND = """(row as list) as nullable text =>
let
    First = fnNormText(if List.Count(row) > 0 then row{0} else null),
    IsRecords = List.AnyTrue(List.Transform(CleaningSettings[FooterRecords], each Text.StartsWith(First, _))),
    IsUnits = List.AnyTrue(List.Transform(CleaningSettings[FooterUnits], each Text.StartsWith(First, _)))
in
    if First = "" then null else if IsRecords then "records" else if IsUnits then "units" else null"""

FN_FOOTER_VALUE = """(row as list) as nullable number =>
    List.First(List.RemoveNulls(List.Transform(List.Skip(row, 1), fnParseNumber)), null)"""

FN_READ_SERVICE_LOG = """(content as binary, fileName as text, fileOrder as number) as table =>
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
    Result"""

SERVICE_LOG_ROWS = """let
    // Every Service Log file in the folder, in lower-case name order, read and classified.
    Files = Table.SelectRows(ExportFiles, each
        Text.EndsWith(Text.Lower([Name]), CleaningSettings[Extension])
        and not Text.StartsWith([Name], CleaningSettings[SkipPrefix])
        and Text.Contains(fnCompactName([Name]), CleaningSettings[ServiceLogMatch])),
    Keyed = Table.AddColumn(Files, "NameKey", each Text.Lower([Name]), type text),
    Sorted = Table.Sort(Keyed, (a, b) => Comparer.Ordinal(a[NameKey], b[NameKey])),
    Ordered = Table.AddIndexColumn(Sorted, "FileOrder", 1, 1, Int64.Type),
    Read = Table.AddColumn(Ordered, "Rows", each fnReadServiceLog([Content], [Name], [FileOrder])),
    Combined = Table.Combine(Read[Rows])
in
    Table.Buffer(Combined)"""

SERVICE_ROWS_FLAGGED = """let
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
    Table.Buffer(Table.RemoveColumns(Flagged, {"keep_index"}))"""

FACT_SERVICE = """let
    Kept = Table.SelectRows(ServiceRowsFlagged, each not [is_duplicate]),
    Columns = Table.SelectColumns(Kept, {"service_id", "service_date", "site_id", "program_id", "household_id",
        "household_size", "service_type", "units", "first_visit", "source_file"})
in
    Columns"""

LOAD_AUDIT = """let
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
    Typed"""

TARGETS_WORKBOOK = """let
    // Every targets workbook in the folder (one per fiscal year is fine), read as workbooks.
    Files = Table.SelectRows(ExportFiles, each
        Text.Contains(fnCompactName([Name]), CleaningSettings[TargetsMatch])
        and Text.EndsWith(Text.Lower([Name]), CleaningSettings[Extension])
        and not Text.StartsWith([Name], CleaningSettings[SkipPrefix])),
    Checked = if Table.RowCount(Files) = 0
        then error Error.Record("ExportFormatError", "No targets workbook found (a file named like Program Targets FY27.xlsx)")
        else Files
in
    List.Transform(Checked[Content], each Excel.Workbook(_, true, true))"""

FACT_TARGET = """let
    Sheet = Table.Combine(List.Transform(TargetsWorkbook, each _{[Item = "Targets", Kind = "Sheet"]}[Data])),
    Filled = Table.SelectRows(Sheet, each [Month] <> null),
    Rows = List.Transform(Table.ToRecords(Filled), (r) => [
        month_start = fnParseDate(r[Month]),
        program_id = Record.FieldOrDefault(ProgramAliases, fnNormText(r[Program]), CleaningSettings[UnmappedId]),
        households_target = Int64.From(r[Households Target])
    ])
in
    Table.FromRecords(Rows, type table [month_start = date, program_id = text, households_target = Int64.Type])"""

MONTHLY_NOTE = """let
    Sheet = Table.Combine(List.Transform(TargetsWorkbook, each _{[Item = "Notes", Kind = "Sheet"]}[Data])),
    Filled = Table.SelectRows(Sheet, each [Month] <> null),
    Rows = List.Transform(Table.ToRecords(Filled), (r) => [
        month_start = fnParseDate(r[Month]),
        program_id = Record.FieldOrDefault(ProgramAliases, fnNormText(r[Program]), CleaningSettings[UnmappedId]),
        site_id = Record.FieldOrDefault(SiteAliases, fnNormText(r[Site]), CleaningSettings[UnmappedId]),
        note = fnAsText(r[Note])
    ])
in
    Table.FromRecords(Rows, type table [month_start = date, program_id = text, site_id = text, note = text])"""

DIM_DATE = """let
    // Whole months from the first to the last service, so the month picker lists only months with data.
    Dates0 = List.Buffer(FactService[service_date]),
    StartDate = Date.StartOfMonth(List.Min(Dates0)),
    EndDate = Date.EndOfMonth(List.Max(Dates0)),
    Dates = List.Dates(StartDate, Duration.Days(EndDate - StartDate) + 1, #duration(1, 0, 0, 0)),
    Base = Table.FromList(Dates, Splitter.SplitByNothing(), {"Date"}),
    Typed = Table.TransformColumnTypes(Base, {{"Date", type date}}),
    MonthStart = Table.AddColumn(Typed, "MonthStart", each Date.StartOfMonth([Date]), type date),
    MonthLabel = Table.AddColumn(MonthStart, "MonthLabel", each Date.ToText([Date], [Format = "MMM yyyy", Culture = "en-US"]), type text),
    MonthSort = Table.AddColumn(MonthLabel, "MonthSort", each Date.Year([Date]) * 100 + Date.Month([Date]), Int64.Type),
    Year = Table.AddColumn(MonthSort, "Year", each Date.Year([Date]), Int64.Type)
in
    Year"""


def export_files_m(source: str) -> str:
    if source == "sharepoint":
        return """let
    // Open the export folder directly: library, then each folder in the path. Listing only this
    // folder keeps refresh fast on a busy site. No gateway needed for scheduled refresh.
    Libraries = SharePoint.Contents(SharePointSiteUrl, [ApiVersion = 15]),
    Path = List.Select(Text.Split(ExportFolderName, "/"), each _ <> ""),
    Folder = List.Accumulate(Path, Libraries, (table, name) => table{[Name = name]}[Content]),
    FilesOnly = Table.SelectRows(Folder, each Value.Is([Content], type binary))
in
    FilesOnly"""
    if source == "folder":
        return """let
    // Every file in a local or network folder, for Power BI Desktop. A scheduled refresh of a
    // local folder needs an on-premises data gateway; the SharePoint mode does not.
    Source = Folder.Files(ExportFolder)
in
    Source"""
    raise ValueError(f"unknown source mode: {source}")


def parameters(source: str, site_url: str, folder_name: str, local_folder: str) -> list[tuple[str, str]]:
    if source == "sharepoint":
        return [("SharePointSiteUrl", site_url), ("ExportFolderName", folder_name)]
    return [("ExportFolder", local_folder.replace("\\", "/"))]


def queries(rules: dict, source: str) -> list[tuple[str, str, str]]:
    """(name, kind, M). kind is 'function', 'staging' (shared expression) or 'table' (loaded)."""
    return [
        ("HeaderAliases", "staging", header_aliases_m(rules)),
        ("SiteAliases", "staging", item_aliases_m(rules["sites"], "site_id")),
        ("ProgramAliases", "staging", item_aliases_m(rules["programs"], "program_id")),
        ("CleaningSettings", "staging", settings_m(rules)),
        ("fnNormText", "function", FN_NORM_TEXT),
        ("fnCompactName", "function", FN_COMPACT_NAME),
        ("fnAsText", "function", FN_AS_TEXT),
        ("fnParseNumber", "function", FN_PARSE_NUMBER),
        ("fnParseDate", "function", FN_PARSE_DATE),
        ("fnIsBlank", "function", FN_IS_BLANK),
        ("fnFindHeader", "function", FN_FIND_HEADER),
        ("fnFooterKind", "function", FN_FOOTER_KIND),
        ("fnFooterValue", "function", FN_FOOTER_VALUE),
        ("fnReadServiceLog", "function", FN_READ_SERVICE_LOG),
        ("ExportFiles", "staging", export_files_m(source)),
        ("ServiceLogRows", "staging", SERVICE_LOG_ROWS),
        ("ServiceRowsFlagged", "staging", SERVICE_ROWS_FLAGGED),
        ("TargetsWorkbook", "staging", TARGETS_WORKBOOK),
        ("FactService", "table", FACT_SERVICE),
        ("LoadAudit", "table", LOAD_AUDIT),
        ("FactTarget", "table", FACT_TARGET),
        ("MonthlyNote", "table", MONTHLY_NOTE),
        ("DimSite", "table", dimension_m(rules["sites"], "site_id", "site_name", rules)),
        ("DimProgram", "table", dimension_m(rules["programs"], "program_id", "program_name", rules)),
        ("DimDate", "table", DIM_DATE),
    ]
