// Function: fnFooterKind
(row as list) as nullable text =>
let
    First = fnNormText(if List.Count(row) > 0 then row{0} else null),
    IsRecords = List.AnyTrue(List.Transform(CleaningSettings[FooterRecords], each Text.StartsWith(First, _))),
    IsUnits = List.AnyTrue(List.Transform(CleaningSettings[FooterUnits], each Text.StartsWith(First, _)))
in
    if First = "" then null else if IsRecords then "records" else if IsUnits then "units" else null
