// Function: fnIsBlank
(row as list) as logical =>
    List.AllTrue(List.Transform(row, each _ = null or Text.Trim(Text.From(_, "en-US")) = ""))
