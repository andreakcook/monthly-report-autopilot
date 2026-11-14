// Function: fnNormText
(value as any) as text =>
let
    AsText = if value = null then "" else Text.Lower(Text.Trim(Text.From(value, "en-US"))),
    Parts = Text.SplitAny(AsText, " _-?#:./()"),
    Kept = List.Select(Parts, each _ <> "")
in
    Text.Combine(Kept, " ")
