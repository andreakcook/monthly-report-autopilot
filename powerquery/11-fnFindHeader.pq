// Function: fnFindHeader
(rows as list) as nullable number =>
let
    Counts = List.Transform(rows, (row) => List.Count(List.Select(row, each Record.HasFields(HeaderAliases, fnNormText(_))))),
    Position = List.PositionOf(List.Transform(Counts, each _ >= CleaningSettings[HeaderMinMatches]), true)
in
    if Position < 0 then null else Position
