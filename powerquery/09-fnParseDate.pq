// Function: fnParseDate
(value as any) as nullable date =>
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
            else Date.FromText(T, [Format = "yyyy-MM-dd", Culture = "en-US"])
