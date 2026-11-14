// Function: fnFooterValue
(row as list) as nullable number =>
    List.First(List.RemoveNulls(List.Transform(List.Skip(row, 1), fnParseNumber)), null)
