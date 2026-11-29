# Republican committee seats by precinct ("empty chairs")

Pennsylvania Republican county committees commonly elect members by election district (precinct), often one committeeman and one committeewoman. County party rules can use different units, seat counts, or appointment procedures. This folder records, county by county, which documented seats are filled, which are empty at a source date, and which cannot be determined from public records.

One file per county: `<county-slug>.json`, where the slug is the county name in lowercase with spaces replaced by hyphens, matching `../data/`.

## What counts as evidence

In order of preference:
1. **County committee roster** published by the county party or the county elections office. A dated roster that explicitly identifies an unfilled seat supports `empty`; an undated blank does not.
2. **Official results of the most recent committee election**, usually the May 2026 general primary in counties that elect in gubernatorial years. A seat with a certified winner is `filled`. A seat with no candidate and no votes is `empty`. A seat with only unidentified write-in totals, or with an unresolved tie, is `unknown`. Some counties publish a separate winner certification that explicitly identifies write-in winners; those seats can be `filled` without storing the winner's name.
3. **Official candidate listing** for that election. A seat with no filed Republican candidate is `empty_no_filer`. Write-ins could still have won, so this is weaker evidence than results.

An **official seat allocation** can establish the number and units of seats without establishing occupancy. County files may use `method: seat_allocation` with every seat `unknown`; a separately sourced roster or result may verify individual filled or empty seats within that inventory. Preserve the allocation's election date so an older seat count is not presented as current membership.

An export whose own header says **UNOFFICIAL RESULTS** does not establish a filled or empty seat, even when it appears on a county website. A county's separate certified winner list can verify the winners it explicitly names. An undated party roster may verify a person it currently lists, but a blank or “Open” cell is not treated as a current vacancy without a dated roster or other confirmation.

Do not apply Pennsylvania Election Code §1405's write-in certification threshold to all county committee seats as a vacancy rule. [Westmoreland County's official 2026 Republican winner certification](https://www.westmorelandcountypa.gov/DocumentCenter/View/35893/Certification-of-The-Republican-Ballot-Results-2026-General-Primary), checked November 28, 2026, identifies committee write-in winners with fewer than ten votes, including a two-vote winner in Adamsburg Borough. Keep seats with unresolved write-ins `unknown` unless the county's own party rules and current result or roster establish a stricter outcome for that county. This also means a statewide statutory threshold alone cannot turn an `unknown` seat into `empty`.

If none of these is public, set `method` to `none_found` and every seat to `unknown`. Never infer a count from party statements, news estimates or other counties.

If official results exist but the party's rules and the ballot disagree on how many committee members a precinct may elect, keep `method` as `election_results`, explain the conflict in `notes`, and leave the unverified seat inventory uncounted. Fayette County is such a case in 2026. The audit flags a zero-seat inventory for follow-up.

Appointments made after an election aren't captured unless a newer roster shows them. Record the date of the evidence in `as_of`.

**Names:** a seat-holder's name may be stored, as `holder`, only when the seat is `filled` and the name is printed in the county's official results (as the winning ballot candidate) or in a published committee roster. Store the name exactly as the source prints it. Never store anything else about a person: no address, phone, email, photo, social-media profile, or information gathered from any other source. Omit names of write-in winners even when the certification identifies them; where no winner is identified, keep the seat `unknown`. Losing candidates' names are never stored.

## File format

```json
{
  "county": "Adams",
  "checked_at": "2026-11-24",
  "method": "roster | election_results | candidate_listing | seat_allocation | none_found",
  "election": "May 19, 2026 General Primary",
  "as_of": "2026-06-08",
  "seats_per_precinct": 2,
  "sources": [{"url": "https://…", "title": "…", "type": "roster | results | candidate_listing | rules", "as_of": "2026-06-08"}],
  "precincts": [
    {"name": "Abbottstown", "seats": [
      {"seat": "Committeeman", "status": "filled"},
      {"seat": "Committeewoman", "status": "empty"}
    ]}
  ],
  "totals": {"precincts": 51, "seats": 102, "filled": 80, "empty": 15, "empty_no_filer": 0, "unknown": 7},
  "notes": "Anything a reader needs to interpret the county's figures."
}
```

- `status`: `filled`, `empty`, `empty_no_filer` or `unknown`.
- `seat`: the label the source uses, such as "Committeeman", "Committeewoman" or "Member".
- `holder` (optional): the name of the person holding a `filled` seat, as described under **Names**.
- `source_url` and `source_checked_at` (optional together on a seat): later public evidence for that specific seat, especially a named member on an undated roster. The county `as_of` continues to describe its base election evidence; a roster's check date must not make every other seat appear current.
- `precincts[].name`: the precinct name as the source prints it.
- `precincts[].map_id` (optional): the matching precinct `id` in `../data/<county>.json`, set by `tools/committee/link-map.mjs` only when the match is unambiguous. Precincts without one aren't drawn on the map.
- `precincts[].source_url` (optional): a direct official document for that precinct, when a county publishes separate precinct reports. The county's `sources` may also include a results index that links them.
- `totals` must equal the counts in `precincts`.
- `coverage: "partial"` with a `coverage_note` keeps a historical or lower-bound seat list on its county page while excluding it from the statewide complete-inventory total. Omit `coverage` only when the listed seats form the full county inventory for that election. The generated summary records excluded counts separately as `partial_total`; they are not current vacancies.
