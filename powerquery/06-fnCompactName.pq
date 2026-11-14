// Function: fnCompactName
(name as text) as text =>
    Text.Select(Text.Lower(name), {"a".."z", "0".."9"})
