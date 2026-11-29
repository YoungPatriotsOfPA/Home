# Education locator data

Generated November 28, 2026 with `python3 education/data/build.py`.

| File | Source | School year / status | Limits |
|---|---|---|---|
| `schools.json` private locations | [NCES Private School Locations](https://catalog.data.gov/dataset/private-school-locations-current) | 2023–24 Private School Survey; catalog updated May 2026 | Coordinates are derived from reported addresses. The survey does not prove current operation, admissions, tuition, or participation in a scholarship program. |
| `schools.json` public locations | [NCES Public School Locations 2024–25](https://catalog.data.gov/dataset/public-school-locations-2024-25) | 2024–25 Common Core of Data; catalog updated May 2026 | Includes public schools in the source; the file does not distinguish a family's assigned school or confirm current operation. |
| `organizations.json` | [PA DCED EITC Scholarship Organizations](https://dced.pa.gov/scholarship-organizations/) and [OSTC Opportunity Scholarship Organizations](https://dced.pa.gov/opportunity-scholarship-organizations/) | Approval-list snapshot checked November 28, 2026 | PA state scholarship lists are **not** the federal §25F SGO list. County is the organization's listed county, not its service area. Contact the organization for eligibility, available awards, and participating schools. |

Verify school operation and recognition in [Pennsylvania EdNA](https://www.edna.pa.gov/). The NCES files are public domain. The site keeps only names, location coordinates, reported addresses, identifiers, and collection year. No family input or location is uploaded by the calculator.
