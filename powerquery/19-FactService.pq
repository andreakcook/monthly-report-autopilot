// Loaded table: FactService
let
    Kept = Table.SelectRows(ServiceRowsFlagged, each not [is_duplicate]),
    Columns = Table.SelectColumns(Kept, {"service_id", "service_date", "site_id", "program_id", "household_id",
        "household_size", "service_type", "units", "first_visit", "source_file"})
in
    Columns
