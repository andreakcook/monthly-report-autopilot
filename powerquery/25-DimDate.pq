// Loaded table: DimDate
let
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
    Year
