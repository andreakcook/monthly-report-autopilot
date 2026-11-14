// Function: fnParseNumber
(value as any) as nullable number =>
    if value = null then null
    else if Value.Is(value, type number) then value
    else
        let
            T = Text.Trim(Text.From(value, "en-US")),
            Kept = Text.Select(T, {"0".."9", ".", "-"}),
            Number = if List.Contains({"", "-", ".", "-."}, Kept) then null else Number.FromText(Kept, "en-US"),
            Bracketed = Text.StartsWith(T, "(") and Text.EndsWith(T, ")")
        in
            if Number = null then null else if Bracketed then -Number.Abs(Number) else Number
