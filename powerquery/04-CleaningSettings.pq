// Staging query (not loaded): CleaningSettings
[
    ServiceLogMatch = "servicelog",
    TargetsMatch = "programtargets",
    Extension = ".xlsx",
    SkipPrefix = "~$",
    HeaderMinMatches = 3,
    FooterRecords = {"total records", "record count"},
    FooterUnits = {"total units", "total quantity"},
    YesValues = {"y", "yes", "true", "1"},
    UnmappedId = "UNMAPPED",
    CanonicalColumns = {"service_id", "service_date", "site", "program", "household_id", "household_size", "service_type", "units", "first_visit"}
]
