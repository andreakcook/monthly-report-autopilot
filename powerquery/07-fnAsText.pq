// Function: fnAsText
(value as any) as text =>
    if value = null then "" else Text.Trim(Text.From(value, "en-US"))
