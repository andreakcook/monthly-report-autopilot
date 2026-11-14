# Measure cards

One card per measure on the report: what it means, where it comes from, who owns it, how often it refreshes, and its target. In an engagement these are agreed with the program leads before anything is built.

| Measure | Definition | Source | Owner | Refresh | Target |
| --- | --- | --- | --- | --- | --- |
| Households served | Unduplicated households with at least one service in the month | Service Log export, Household ID | Program leads | Weekday mornings | Per program, Targets sheet |
| Services delivered | Count of service rows after duplicates are set aside | Service Log export, Service ID | Program leads | Weekday mornings | None |
| New households | Households whose First Visit flag is Y on a service in the month | Service Log export, First Visit | Program leads | Weekday mornings | None |
| Units delivered | Sum of units: pounds of food, lessons, club days or classes, by program | Service Log export, Units | Program leads | Weekday mornings | None |
| Pounds of food | Units delivered for the Food Pantry | Service Log export | Food Pantry lead | Weekday mornings | None |
| Target status | At or above target when households served is at least the month's target | Service Log plus Targets sheet | Program director | Weekday mornings | Targets sheet |
| Households change | Households served this month minus last month, by program and site | Service Log export | Program leads | Weekday mornings | None |
| Load check | Every file's data rows and units match its own footer, and every row is kept or a counted duplicate | Service Log export footers | Report owner | Weekday mornings | Every file ties |

**Counting rules.** A household is counted once per month however many times it was served. A service that appears in two files is counted once, from the file that sorts first by name. The report month is the latest month with data unless a month is picked. Targets from every targets workbook in the folder are added together, so keep one workbook per fiscal year with no overlapping months.
