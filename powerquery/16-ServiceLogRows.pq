// Staging query (not loaded): ServiceLogRows
let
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
    Table.Buffer(Combined)
