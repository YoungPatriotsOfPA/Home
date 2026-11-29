# Committee seat pipeline

Rebuilds `war_map/committee/<county>.json` from a county's official results, so the
Empty chairs layer can be refreshed after every election without hand edits.
The evidence rules and file format are in [`../../committee/README.md`](../../committee/README.md).

```
counties.json        where each of the 67 counties publishes results (platform, election ID, cycle)
run.mjs              import one county's export -> check -> write county file -> rebuild summary.json
audit.mjs            read-only audit of all 67 county files, dates, sources and unresolved seats
add-holders.mjs      add holder names to a county file's filled seats from an export, keeping its statuses
link-map.mjs         link every county file's precincts to the map's precinct ids (map_id), then rebuild summary
link-chester-cardinals.mjs  restore Chester's 71 exact directional-abbreviation links (called by link-map.mjs)
link-fayette-map.mjs      link 55 Fayette precincts; leave 11 consolidated districts unlinked (called by link-map.mjs)
link-lancaster-map.mjs    restore 74 exact Lancaster precinct aliases; City 7-8 remains split (called by link-map.mjs)
link-lackawanna-map.py  restore 65 exact Lackawanna name links; leave 12 opaque map IDs unlinked (called by link-map.mjs)
link-northampton-map.mjs  restore seven exact Northampton precinct aliases (called by link-map.mjs)
link-pa-exact-aliases.mjs  restore exact Williams/Dauphin and Jackson 1/York map aliases (called by link-map.mjs)
link-pa-stable-aliases.mjs restore pinned one-to-one county/map labels in 18 counties; reject changed inventories (called by link-map.mjs)
link-washington-stable.mjs  omit stale Washington shapes in 2026-consolidated municipalities (called by link-map.mjs)
lib/clarity.mjs      reader for Clarity/Scytl sites (results.enr.clarityelections.com)
lib/electionware.mjs reader for Electionware "Election Summary" PDFs (checks each contest against its own total)
lib/textreport.mjs   configurable reader for other text-layout results PDFs (Bucks, Montgomery, Lancaster, Chester)
lib/winners.mjs      reader for an official winners-list spreadsheet (Philadelphia); reads only race and name
lib/roster.mjs       reader for a committee roster table PDF (Lawrence); reads only precinct and member name
lib/htmllines.mjs    reader for a saved official results web page (Monroe)
import-monroe-roster.py  reconcile the current county GOP member page with Monroe's official seat allocation
verify-concord-roster.py  check Delaware's four newly filled Concord Township seats against saved party roster text
name-delaware-party-2024-crosscheck.py  name three Bethel/Concord members where party rosters and sex-specific county results agree
import-westmoreland.mjs  reconcile official summary PDF with the separate winner certification
import-fayette-2026-allocation.py  verify 2026 bylaws, precincts and certified GOP committee results
import-lancaster-writein-threshold.py  apply Lancaster's ten-vote write-in rule to certified precinct results
import-cumberland-writein-threshold.py  apply Cumberland's own write-in election rule to official 2026 contests
import-dauphin-2026-names.py  verify all 316 Dauphin sex-specific contests and refresh named ballot winners
name-mifflin-2026-winners.py  name 36 Mifflin ballot winners in the pinned official summary without changing seat statuses
name-bradford-2024-winners.py  name 43 Bradford ballot winners in the pinned FINAL summary without changing seat statuses
name-lancaster-2026-two-winners.py  name two certified Lancaster committeewomen omitted by the general importer
name-luzerne-2024-ballot-winners.py  name six Luzerne ballot winners omitted by the general importer
name-wyoming-2024-ballot.py  name 23 Wyoming printed 2024 candidates in the pinned county results
name-venango-2024-ballot.py  name 15 Venango printed 2024 candidates in the pinned county results
name-clarion-susquehanna-winners.py  name 21 Clarion and 20 Susquehanna ballot winners from SHA-pinned official PDFs
name-lawrence-2026-roster.py  name six Perry/Pulaski members from the pinned November 2026 county roster
name-columbia-2026-ballot-winners.py  name 26 Columbia certified ballot winners from the pinned county PDF without changing statuses
name-greene-2026-ballot-leaders.py  name 25 Greene top-vote ballot candidates from the pinned final results HTML; leave second seats unresolved
import-forest-2026-ballots.py  verify nine county-hosted 2026 Republican sample ballots
verify-centre-allocation.py  check two chair-appointed seats per each of 87 2026 precincts
verify-fulton-allocation.py  check 13 municipality allocations against the current county GOP page
verify-mckean-allocation.py  check 42 election districts and sex-specific committee contests
verify-union-allocation.py  reconcile 26 state-reported districts with the county's two-seat rule
verify-erie-2026-roster.py  check Erie's June 8 elected-member PDF against named precinct winners; leave blanks unknown
import-armstrong-2026.py  reconcile Armstrong's 62 official 2026 precinct PDFs
import-lackawanna-writein-names.py  name 128 certified positive-vote GOP write-in winners without changing statuses
armstrong-2026-index.json  official Armstrong precinct report URLs and order
../import-gloucester-nj-committee.py  validate and rebuild Gloucester NJ's 229 county-hosted result tables
../refresh-mercer-nj-roster.py  reconcile the dated Mercer NJ clerk XLS roster with all 249 districts
../verify-adams-wi-districts.py  reconcile Adams County's 20 districts with the clerk notice and state census tables
../build-wisconsin-statutory-districts.py  build small-municipality Wisconsin districts from official statewide tables and two clerk-submitted ward snapshots
../import-wayne-ny-committee.py  reconcile all Wayne NY town GOP pages with its 2026 BOE election districts; minimum capacity only
lib/rules.mjs        vote totals -> filled / empty / unknown, with the winner's name on filled seats
lib/match.mjs        precinct-name matching against the map (strict -> loose -> abbreviations, one-to-one only)
lib/validate.mjs     totals, allowed fields (holder only on filled seats), map ids against the map
.cache/              raw exports, git-ignored because they list losing candidates' names
```

For Mifflin, download the county's [June 4, 2026 official primary summary](https://www.mifflincountypa.gov/getmedia/1c448b72-97ad-43ff-8e51-973cc96ef3bf/2026-Primary-Election-Official-Results) as a PDF, then run `python3 -I war_map/tools/committee/name-mifflin-2026-winners.py <results.pdf>` to verify its pinned SHA-256, all 26 contest allocations, and the 36 already counted ballot winners. Add `--write` after review. A revised report or later election requires a new source review and hash; the importer does not infer current occupancy from an election result.

For Clarion and Susquehanna, download their [2024 official Clarion report](https://cms9files.revize.com/clarioncountypa/calendar_app/Document%20Center/Department/Election/Archived%20Election%20Results/2024%20Primary%20County%20Wide%20Election%20Results.pdf) and [2026 official Susquehanna report](https://susqco.com/getmedia/d5a1316c-a32e-496d-bd3c-9a0cac859a2c/2026-Primary-Official-Summary-Report.pdf). Run `python3 -I war_map/tools/committee/name-clarion-susquehanna-winners.py --clarion-pdf <clarion.pdf> --susquehanna-pdf <susquehanna.pdf>` to verify their pinned SHA-256, exact printed candidates, and that each candidate outpolled all write-ins combined. Add `--write` to update only the already filled seats. Later elections need reviewed source editions and an updated importer.

For Bradford, save the county's [April 29, 2024 FINAL primary summary](https://www.bradfordcountypa.gov/DocumentCenter/View/358/2024-Primary-Results-PDF) as a PDF, then run `python3 -I war_map/tools/committee/name-bradford-2024-winners.py <results.pdf>` to verify the pinned SHA-256, 61 contest allocations, and 43 already counted ballot winners. Add `--write` after review. Named write-in recipients remain unknown until certified acceptance or a current party roster is available.

For Lancaster's two formerly unnamed filled committeewoman seats, save the [official June 2, 2026 detailed results](https://electionresults.lancastercountypa.gov/cdn/results/01000000-0c90-bed5-2b89-08dc580b8c0e/Detailed%20Results_2b17c9e4-4bdc-46c9-8fac-fd472d371665.PDF), then run `python3 -I war_map/tools/committee/name-lancaster-2026-two-winners.py <results.pdf>` and add `--write` after review. The script checks the pinned PDF edition and exact precinct, vote and write-in rows.

For Luzerne's six formerly unnamed filled ballot winners, save the [county-posted 2024 primary results](https://www.luzernecounty.org/DocumentCenter/View/43924/2024-Primary-Election-Results), then run `python3 -I war_map/tools/committee/name-luzerne-2024-ballot-winners.py <results.pdf>` and add `--write` after review. The script checks the pinned report and exact ballot rows; the 2024 report does not verify current occupancy.

For Wyoming, save the county's [2024 official presidential primary report](https://wyomingcountypa.gov/wp-content/uploads/2024-OFFICIAL-Presidential-primary.pdf), then run `python3 -I war_map/tools/committee/name-wyoming-2024-ballot.py <results.pdf>` to verify its pinned SHA-256, 28 precinct rows and 23 already counted printed candidates. Add `--write` after review. The report's write-in totals do not establish who accepted a committee seat; the named candidates are an election snapshot, not current membership.

For Venango, save the county's [2024 official primary report with write-ins](https://www.venangocountypa.gov/Documents/Government/Voters%20and%20Elections/Election%20Results%20Archive/2024%20Generl%20Primary%20Summary%20Report%20with%20write-ins.pdf), then run `python3 -I war_map/tools/committee/name-venango-2024-ballot.py <results.pdf>` to verify its pinned SHA-256, all 88 committee contests and 15 already counted printed candidates. Add `--write` after review. Write-in recipients and subsequent membership changes remain unresolved.

For Lawrence, save the [county committee roster revised November 19, 2026](https://lawrencecountypa.gov/getmedia/22a187c1-6e6d-4ea9-88a4-d7db094171e9/REPUBLICAN-COUNTY-COMMITTEE-2026-updated-NOV-19-2026.pdf) as a PDF. Run `python3 -I war_map/tools/committee/name-lawrence-2026-roster.py <roster.pdf>` to check its SHA-256 and the six Perry/Pulaski names against already-filled seats; add `--write` after review. The importer does not change vacancies or infer changes after the roster date.

For Delaware PA, save the [2024 write-in report](https://www.delcopa.gov/sites/default/files/2025-07/Write-in%20Cumulative%20Results%20with%20Aliases-5-1-2024%2004-55-31%20PM.pdf), [Bethel party roster](https://www.betheltownshiprepublicanparty.com/committee-people), and [Concord party roster](https://www.concordrepublicans.com/our-team) as a PDF and two HTML files. Run `python3 -I war_map/tools/committee/name-delaware-party-2024-crosscheck.py <results.pdf> <bethel.html> <concord.html>` to check pinned source editions and three precinct-and-sex-specific matches; add `--write` after review. The county PDF is marked unofficial, so current party roster corroboration is required. Names without an exact seat match remain unassigned.

Dauphin County's [official 2026 primary results](https://elections.dauphincounty.gov/?key=41)
link to the complete [results by race/precinct](https://elections.dauphincounty.gov/Precinct?key=41).
Save the full visible text of the latter page (or its HTML) as `dauphin-2026.txt`,
then run `python3 -I war_map/tools/committee/import-dauphin-2026-names.py
dauphin-2026.txt --checked-at YYYY-MM-DD`. The dry run requires 316 distinct
Republican committeeman/committeewoman contests across the 158 existing
precincts and checks the vote rows against all 114 filled, 21 empty, and 181
unknown positions. After reviewing the output, add `--write` to refresh the
114 named ballot winners, then rebuild `committee/summary.json` separately.
The county publishes anonymous write-ins as an aggregate `WRITE-IN1` row; the
importer never names these or infers later appointments. If a result or county
inventory changes, it stops for review rather than silently altering statuses.
The parser was dry-run against the county's actual saved results HTML on
November 28, 2026 and reconciled all 316 contests; `--checked-at` must be a real
calendar date no later than the current date in Pennsylvania.

Erie County's [June 8, 2026 elected-member roster](https://www.eriecountycouncilpa.gov/uploads/modules/resources/618899_erie_republican_committee_members_2026_pri..pdf)
identifies two accepted write-in winners absent from the ordinary result export.
Save the PDF and run `python3 -I war_map/tools/committee/verify-erie-2026-roster.py
<saved.pdf>` to check its pinned hash, all 149 precinct rows, and the named
winners against `committee/erie.json`. Blank roster cells do not establish
current vacancies after possible appointments. Rebuild the PA summary after
updating the county file from a later dated roster.

Monroe's undated [party member roster](https://www.monroecountygop.com/members)
lists the current member names and labels some positions "Vacant." Save its HTML,
then run `python3 -I war_map/tools/committee/import-monroe-roster.py <saved.html>`
to validate and add `--write` to update. The importer requires 55 precincts and
114 positions to match the official 2026 results. It counts listed members as
filled; an undated "Vacant" label remains unknown rather than a confirmed
current vacancy.

Lycoming County's [Voter Services page](https://www.lycomingcountypa.gov/government/departments/voter_services/index.php)
links a dated `Republican Committee` PDF. Download it, extract text with
`pdftotext -raw roster.pdf roster.txt`, then run
`python3 -I war_map/tools/committee/import-lycoming-roster.py roster.txt --pdf roster.pdf`.
Review the 80-precinct, 160-position reconciliation and add `--write` to update.
The importer checks the 2026–2030 term, all precinct labels and the four-page
print date; a printed `Vacant` is an empty seat only as of that date. Rebuild
`committee/summary.json` with `node war_map/tools/build-committee-summary.mjs`.

Schuylkill County's [election results page](https://www.schuylkillcountypa.gov/departments/election_bureau/election_results.php)
now links the **2026 Primary Official Final Results** PDF. Download that report
and run `python3 -I war_map/tools/committee/import-schuylkill-official.py report.pdf`;
review the 125-contest reconciliation, then add `--write` and rebuild the PA
summary. The importer pins the June 8, 2026 PDF hash. A named ballot candidate
with votes is filled at the source date; no candidate and zero votes is empty;
write-in-only contests stay unknown without a separately certified accepted
winner. The county manifest points to the official report rather than the old
unofficial export.

Peters Township's [public Republican Committee roll call](https://ptgop.com/)
is rendered from its [site script](https://ptgop.com/app.js). Download the script
and run `python3 -I war_map/tools/committee/import-peters-roster.py app.js`;
inspect the four positive Washington County matches and add `--write` to update.
The importer pins the script hash and checks all 12 Peters precincts. Its
undated `Vacant` label is not a verified current vacancy, especially where it
conflicts with a named election winner. Rebuild the PA summary afterward.

The [Warwick Area Republican Committee member page](https://www.warwick-republicans.com/about)
lists both members in each of 16 Lancaster County precincts. Save its HTML and
run `python3 -I war_map/tools/committee/import-warwick-roster.py <saved.html>
--checked-at YYYY-MM-DD` to review, then add `--write` to add positively named
members. The importer checks the complete 16-precinct inventory, changes only
unresolved seats, and reports name differences from official election winners
for review. Its undated `VACANT` labels do not establish a verified vacancy.
Rebuild `committee/summary.json` afterward.

The [Concord Township Republican committee roster](https://www.concordrepublicans.com/our-team)
names members by precinct. Save the visible page text and run
`python3 -I war_map/tools/committee/verify-concord-roster.py saved-page.txt`.
This checks the four Delaware County seats added from precincts 3, 9, and 10.
The page is undated, so unlisted names cannot verify an empty seat; a changed
name needs manual review before updating county data.

Chester Area 1's [committee people page](https://www.chescoarea1gop.com/) lists
both West Nantmeal members. Save its HTML and the county's [official 2026
primary summary](https://www.chesco.org/DocumentCenter/View/85012) as local
files, then run `python3 -I war_map/tools/committee/import-chester-area1-roster.py
<page.html> <results.pdf>`. The importer checks both source hashes, the named
write-in result, and the existing first seat before marking the second seat
filled. Refresh the snapshots and review any changed hash before rerunning;
then rebuild the PA summary. The party page is undated, so its listed members
are verified only at the page check date.

Berks County's [official 2026 Grand Totals report](https://www.berkspa.gov/getmedia/3b6ee6f8-7498-47d9-bf3c-ab7203d0517e/Summary-Report-5-19-2026.pdf)
prints two named county-committee write-in winners. Save that PDF and run
`python3 -I war_map/tools/committee/import-berks-certified-writeins.py
<report.pdf>` to check its hash, vote counts, and the already-filled target
seats before recording their names. Then rebuild the PA summary. Anonymous
write-in totals and later appointments remain unverified.

Crawford County's [2026 Republican local-results certificate](https://crawfordcountypa.net/wp-content/uploads/2026/02/final-signing-Republican-Local-Races.pdf)
names three additional committee winners in Blooming Valley Borough and West
Fallowfield Township. It also records no candidate or scattered write-in vote
for Conneautville Borough's two positions. Save the PDF and run `python3 -I
war_map/tools/committee/import-crawford-certified-local.py <certificate.pdf>`.
The importer checks its hash, all 61 precinct pages, the three named results,
and Conneautville's zero before changing those five statuses. Rebuild the PA
summary afterward. Other scattered votes and later appointments remain
unknown.

Lackawanna County's [certified 2026 write-in names report](https://www.lackawannacounty.org/Document_center/Department/Elections/WI.6.8.2026.pdf)
names 128 Republican district committeeman or committeewoman winners with
positive votes. Save the PDF from the county's [Certified Election Results
page](https://www.lackawannacounty.org/government/departments/elections/certified_election_results.php),
then run:

```bash
python3 -I war_map/tools/committee/import-lackawanna-writein-names.py --pdf /path/to/WI.6.8.2026.pdf --checked-at YYYY-MM-DD --dry-run
python3 -I war_map/tools/committee/import-lackawanna-writein-names.py --pdf /path/to/WI.6.8.2026.pdf --checked-at YYYY-MM-DD --write
```

The importer pins the PDF hash, reconciles all 326 committee contests and all
128 positive-vote winner markers, and adds names only to seats already marked
filled. It rejects changed statuses or mismatched names and excludes the one
zero-vote row marked `WINNER`. A later election needs a reviewed report and updated importer;
this script does not establish current occupancy or resolve the 100 remaining
unknown seats. Rebuild `committee/summary.json` after a write.

Cumberland County's [published GOP bylaws](https://gopccpa.org/wp-content/uploads/2024/09/2022-02-08_ccrc_bylaws.pdf)
require a write-in committee member to receive at least the petition-signature
number of votes. The county's [2026 petition instructions](https://www.cumberlandcountypa.gov/DocumentCenter/View/52876/Nomination-Petition-Instructions)
set that number at ten. Save both PDFs and the [official Republican result
book](https://records.ccpa.net/Weblink_Public/ElectronicFile.aspx?docid=1897331&dbid=7&repo=County-of-Cumberland-8),
then run `python3 -I war_map/tools/committee/import-cumberland-writein-threshold.py
results.pdf guide.pdf bylaws.pdf`. The hash-pinned importer changes an unknown
position only when its sex-specific contest had no named ballot candidate and
fewer than ten total write-in votes. Use `--write` after reviewing the result,
then rebuild the PA summary. These election-date empty positions may have been
filled by later party appointments. Cumberland's rule is not applied to other
counties without supporting county election rules or winner records.

Wayne County's [updated 2024 primary notice](https://aging.waynecountypa.gov/DocumentCenter/View/6426/UMOVA-and-FWAB-primary-notice-3-13-2024pdf)
allocates one female and one male Republican County Committee position to each
of 35 districts. The [2026 official-results page](https://www.waynecountypa.gov/1089/2026-General-Primary-Election-Official-R)
and precinct report show the same 35 voting districts, but no 2026 Republican
committee contest. Its 70 recorded positions therefore carry the **2024
allocation date**, with every occupant unknown. After the next committee
election, compare the county's new notice and precinct list to the 35 names in
`committee/wayne.json`, then import certified winners or a dated party roster.
Do not turn absent candidates, a missing contest, or an undated party directory
into empty seats. The county's older DocumentCenter PDF links returned HTTP 404
to scripted downloads on November 28, 2026; review the county-hosted notice in
a browser if a saved copy is needed.

Fayette County's [2026 GOP bylaws](https://fayettepagop.com/wp-content/uploads/2026/06/FCRC-by-laws-2026-03.pdf)
authorize up to three county committee members in each precinct. Save those
bylaws, the county's [2026 precinct ballot page](https://www.fayettecountypa.org/832/NOVEMBER-3-2026-Sample-Ballots-Precinct-),
and the [certified 2026 primary Summary ZIP](https://results.enr.clarityelections.com/PA/Fayette/126353/374669/reports/summary.zip).
Run `python3 -I war_map/tools/committee/import-fayette-2026-allocation.py
bylaws.pdf precincts.html summary.zip` to verify all 66 precincts, 198
authorized positions, and the clear filed-candidate winners. Use `--write`
after reviewing the reconciliation, then rebuild the PA summary. Unresolved
write-ins and later appointments remain unknown; the older map's 77 precinct
polygons do not match the 2026 districts.

Forest County's [official 2026 primary sample ballots](https://www.co.forest.pa.us/Sample%20Ballots%202026%20Primary.pdf?t=202605011432000)
allocate one male and one female Republican committee position in each of nine
precincts. Save the PDF and run `python3 -I
war_map/tools/committee/import-forest-2026-ballots.py ballots.pdf --ocr` to
check the pinned PDF and all nine scanned Republican ballots. Use `--write`
after reviewing the result, then rebuild the PA summary. Sample ballots show
authorized positions but do not establish winners, current occupants, or
vacancies; the election cycle length is still unconfirmed.

Centre County's [GOP bylaws](https://centre.gop/the-bylaws-of-the-ccrc/)
authorize two chair-appointed Republican members per precinct. The [official
2026 election summary](https://centrecountypa.gov/DocumentCenter/View/43878/Election-Summary)
reports 87 precincts, giving 174 authorized positions with all occupants
unknown. Save both source files, then run `python3 -I
war_map/tools/committee/verify-centre-allocation.py bylaws.html summary.pdf`
to check the pinned sources and stored capacity. Appointments require a
separate dated roster before any seat can be marked filled or vacant.

The [Department of State 2026 primary precinct-returns bulk file](https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/bulk-data/2026-general-primary/er/electionreturns_2026_primary_precinctreturns.txt)
was checked November 28, 2026 as a possible statewide refresh source. Its
93,814 rows contain only `GOV`, `LTG`, `USC`, `STS`, and `STH` office codes;
county committee contests are absent. Continue to use county result and roster
sources for committee seats. The statewide file cannot establish a local
committee winner, vacancy, or complete seat allocation.

## Running a county

1. Open the county's results page (`clarity.site` and `clarity.election_id` in `counties.json`),
   choose **Downloads -> Summary CSV**, and save `summary.zip`. Clarity refuses scripted and headless
   requests (HTTP 403), so this download is done by a person.
2. Put the version number from the download link (`.../<election_id>/<version>/reports/summary.zip`)
   in `clarity.version`.
3. From the repository root:

   ```bash
   node war_map/tools/committee/run.mjs allegheny --file ~/Downloads/summary.zip --dry-run
   ```

   The report shows the totals before and after and any warnings. Drop `--dry-run` to write the county
   file and rebuild `committee/summary.json`. The county file records the export's URL and SHA-256.

`--as-of YYYY-MM-DD` overrides the evidence date. By default it's the date the export was generated.

Filled seats get `holder`: the winner's name exactly as the results print it. Nothing else about a person is
stored (see `../../committee/README.md`, "Names"). Each precinct gets `map_id` when it matches a map precinct
unambiguously; unmatched precincts are listed in the report and aren't drawn on the map.

After changing `lib/match.mjs`, refresh every county's links without re-importing:

```bash
node war_map/tools/committee/link-map.mjs
```

## Post-election audit

Run the read-only audit before collecting new exports and again after importing them:

```bash
node war_map/tools/committee/audit.mjs --since 2026-06-01
node war_map/tools/committee/audit.mjs --since 2026-06-01 --json > /tmp/pa-committee-audit.json
```

Set `--since` to the evidence cutoff for the election being reviewed; committee cycles differ by county, so an older county is flagged for review, not automatically called vacant. The audit checks every county file against `counties.json`, recounts seats, validates map links, requires a source URL and real checked/evidence dates, and flags partial inventories, counties with no seat evidence, unresolved seat inventory, or older evidence. It prints unknown seats separately. A missing source publication date is a review item; some official directories have only a year or month, which the audit accepts. It never changes published data.

Where `counties.json` has a verified, non-null `cycle_years`, the audit also computes the latest expected committee primary from the county file's dated `election` and flags evidence older than that primary. It does not apply the map's unconfirmed four-year display default. Chester County's 2026 voter-services guide quotes the Republican bylaw requiring a biennial election in even-numbered years, so its verified cycle is two years. The operator's `--since` cutoff is a review aid, not proof that every county held a committee election then. After confirming a cycle from county party rules, record it in `counties.json` and rerun the audit.

Add `--check-urls` to probe every unique source URL with a 4-second ranged HTTP request (up to 12 requests at once). The JSON report includes each HTTP status or network error. Link probes are informational and never change the audit's exit code or seat counts: county sites may block scripts, a restricted network may fail DNS or TLS, and a reachable link does not prove the PDF or roster still contains the right election. Open flagged links and verify their contents before publishing.

`--fail-on-review` (with `--since`) exits 2 when any county needs evidence review; data errors exit 1. JSON output includes the exact source URLs, date, method and map warnings for each county. Do not convert an unknown or `empty_no_filer` seat to `empty` because a new election has passed: obtain a certified result or a current roster first. For counties with a supported reader, use `run.mjs <county> --file <official export> --dry-run`, inspect its warnings and before/after totals, then run without `--dry-run`. For special formats use the county-specific importer or an evidence-backed manual update. When the evidence method or election description changes, update that county's `current_method` and `election` in `counties.json`; the audit flags mismatches. Rebuild `node war_map/tools/build-committee-summary.mjs` and rerun the audit. The audit runs `build-committee-summary.mjs --check` without changing files and fails if the published summary or vacancy map is stale.

## Platforms

| Platform | Counties | Reader |
|---|---|---|
| `clarity` | Allegheny (run.mjs); York, Crawford, Delaware (add-holders.mjs) | `lib/clarity.mjs` |
| `electionware` | Cambria | `lib/electionware.mjs` |
| `textreport` | 31 counties, from Bucks to Juniata (add-holders.mjs); see counties.json | `lib/textreport.mjs` |
| `winners` | Philadelphia (add-holders.mjs) | `lib/winners.mjs` |
| `roster` | Lawrence (add-holders.mjs) | `lib/roster.mjs` |
| `htmllines` | Monroe (add-holders.mjs) | `lib/htmllines.mjs` |
| `livevoterturnout` | Franklin, Lehigh | not yet |
| `manual` | the rest: Dauphin (web app), Pike, Clarion, Venango, Potter (refuse scripted requests), Mifflin and Columbia (county-specific PDF importers), Franklin and Greene (web pages), Bradford, Snyder, Wyoming, Susquehanna (other layouts) | county-specific importers where listed above |

Westmoreland uses two official PDFs: the [summary report](https://www.westmorelandcountypa.gov/DocumentCenter/View/35896/Official-Results) and [Republican winner certification](https://www.westmorelandcountypa.gov/DocumentCenter/View/35893/Certification-of-The-Republican-Ballot-Results-2026-General-Primary). Save both under `.cache/westmoreland/` and run `node war_map/tools/committee/import-westmoreland.mjs --summary <summary.pdf> --cert <certification.pdf>`. The importer checks every contest's vote sum, reconciles all 306 contests with the certification, and stores only winning ballot candidate names. Certified write-in winners count as filled but their names are omitted.

Armstrong's [official 2026 results index](https://www.co.armstrong.pa.us/index.php/county-government-m/elections-voters-registration-m/past-election-results-m-evr?catid=12&id=350%3Aelection-results-official-may-2026-a&layout=edit&view=article) links 62 numbered precinct PDFs. Save `1.pdf` through `62.pdf` in one directory, then run `python3 war_map/tools/committee/import-armstrong-2026.py --pdf-dir <directory>` to review, adding `--write` to update. The importer checks every PDF against its saved SHA-256 and the official URL index, validates precinct order, and records only ballot winners whose votes exceed every possible individual write-in; unresolved write-ins stay unknown. Review and update the hashes if the county revises a PDF. It needs `pdftotext`.

Carbon's [official results directory](https://www.carboncountypa.gov/services/elections_voter_registration/results/past.php) links its 2026 primary PDF under **Current**. Committee contests use municipal units, sometimes covering several voting precincts, and each prints its own `Vote for` allocation. After the next committee election, enumerate every Republican Committee Person contest, check that the report is final and all precincts are reported, sum the printed allocations, and reconcile every municipal unit in `carbon.json`. Do not carry forward the 2026 count of 99 or infer a winner or vacancy from an unaccepted write-in or a missing ballot candidate. Keep unmappable municipal units unlinked to individual map precincts, update the source date and `counties.json`, rebuild the summary, and rerun the audit. The direct PDF URL returned HTTP 404 to scripted requests on November 28, 2026, although the county directory's link opened the complete report in a web reader.

For Gloucester, NJ, export the county-hosted [Republican County Committee search](https://electionhistory.gloucestercountynj.gov/search?gf=e&e[0]=19&bq=false&coff[0].i=586) as CSV and save its district contest CSVs. Run `python3 -I war_map/tools/import-gloucester-nj-committee.py --search-csv <search.csv> --contest-dir <district-csv-directory>` to validate, then add `--write` to update. `--fetch` downloads missing contest CSVs from the county-hosted database. The importer checks all 229 districts and vote arithmetic, preserves unfiled ballot positions as occupancy-unverified, and does not infer a second winner without sex-specific certification. Review the two source Vote-for-1 anomalies before any future seat-allocation change, then rebuild the NJ summary with `python3 -I war_map/tools/build-state-committee.py nj`.

For Mercer, NJ, save the clerk's [Republican County Committee XLS roster](https://www.mercercounty.org/government/county-clerk/elections/election-related-links), install `xlrd==2.0.2`, and run `python3 war_map/tools/refresh-mercer-nj-roster.py roster.xls --checked-at YYYY-MM-DD` to validate. Add `--write` to update the county, then rebuild NJ with `python3 -I war_map/tools/build-state-committee.py nj`. The importer reads only district and member-name columns, checks 249 two-seat districts against the previous file plus six new West Windsor districts, and pins the XLS hash. Blank rows remain unknown, not vacant. Review any changed district allocation before adapting the importer after the next election.

For Wayne, NY, save the [2026 BOE polling-site PDF](https://www.waynecountyny.gov/DocumentCenter/View/21806/PE26-POLL-SITES?bidId=) and the 15 public [town committee pages](https://www.waynecountynygop.org/town-committees) as a JSON object keyed by lowercase town slug. Run `python3 -I war_map/tools/import-wayne-ny-committee.py --poll-sites <notice.pdf> --pages <town-pages.json>` to verify, then add `--write` to update and rebuild with `python3 -I war_map/tools/build-state-committee.py ny`. The importer checks every town's district count against the BOE's 67-district notice and counts only names posted by the party as filled at the check date. “Vacant” and omitted names remain unknown because the pages are undated. [New York Election Law § 2-104](https://www.nysenate.gov/legislation/laws/ELN/2-104) guarantees at least two members per district but permits more under county rules; Wayne remains partial until its current filed rule or allocation statement is verified.

For Wyoming County, NY, save its [official June 2025 primary results](https://www.wyomingcountyny.gov/DocumentCenter/View/18253/2025-June-Primary-Official-Results) as a PDF. Run `python3 -I war_map/tools/committee/name-wyoming-ny-2025-eagle.py <results.pdf>` to verify the pinned SHA-256 and the two Eagle Republican Committee winners; add `--write` after review, then rebuild `ny`. Only Eagle's two minimum seats are resolved. The county's other seats and full GOP allocation remain unverified.

For Rockland, NY, save the [official 2026 primary summary by contest PDF](https://app.enhancedvoting.com/cdn/results/f618f39e-2c4d-4aef-bc04-95cb530a29f9/Summary%20Results%20with%20Contest-Level%20Details_ccb6360c-53ff-4291-9305-e9d3708313f1.PDF). Run `python3 -I war_map/tools/committee/name-rockland-ny-2026-winners.py <results.pdf>` to verify the pinned SHA-256 and 29 already-counted winners in eight contested districts; add `--write` after review, then rebuild `ny`. The tied Clarkstown seats and the countywide allocation discrepancy remain unresolved, so Rockland stays partial.

For Adams, WI, download the [state minor-civil-division table](https://doa.wi.gov/DIR/Final_Ests_MCD_2026.xlsx), [whole-municipality table](https://doa.wi.gov/DIR/Final_Ests_Muni_2026.xlsx), and [county clerk's April 2026 notice](https://storage.googleapis.com/juniper-media-library/80/2026/03/Type%20D%20Notice%20-%20April%207%202026%20Spring%20Election.pdf) to `/private/tmp/wi_2026_mcd.xlsx`, `/private/tmp/wi_2026_muni.xlsx`, and `/private/tmp/wi_adams_apr2026_notice.pdf`. Run `python3 -I war_map/tools/verify-adams-wi-districts.py`. It checks the pinned source editions, all 20 municipality names, and the 2020 Census threshold in [Wis. Stat. § 8.17](https://docs.legis.wisconsin.gov/statutes/statutes/8/17). Adams lists 19 county-specific seats; Wisconsin Dells' one seat is recorded at state level because § 8.17(5)(a) assigns county committee membership by residence. The clerk's polling-place notice cannot establish which county its representative belongs to or whether any position is occupied. Update the hashes after reviewing any revised source, then rebuild with `python3 -I war_map/tools/build-state-committee.py wi`.

For Wisconsin's cross-county seats, save the same 2026 DOA minor-civil-division workbook and [January and July LTSB municipal ward snapshots](https://services1.arcgis.com/FDsAtKBk8Hy4cAH0/ArcGIS/rest/services/WI_Municipal_Wards_July/FeatureServer/0). Run `python3 -I war_map/tools/build-wisconsin-cross-county-seats.py --mcd <workbook> --january <january-json> --july <july-json> --write`, then `python3 -I war_map/tools/build-state-committee.py wi`. The importer verifies pinned source editions and lists 33 one-seat municipalities that cross county lines and have 2020 population at most 7,500. They are separate from county totals until a current member's county of residence is documented. Other cross-county municipalities still need allocation research; no occupant or vacancy is inferred.

For Lincoln, WI, save the [2026 DOA minor-civil-division workbook](https://doa.wi.gov/DIR/Final_Ests_MCD_2026.xlsx), the January and July 2026 [LTSB municipal ward snapshots](https://services1.arcgis.com/FDsAtKBk8Hy4cAH0/ArcGIS/rest/services/WI_Municipal_Wards_July/FeatureServer/0), and the [county party executive page](https://rplcwi.com/executive-committee-) as HTML. Run `python3 -I war_map/tools/verify-lincoln-wi-districts.py --mcd <workbook> --january <january-json> --july <july-json> --roster <party-html>` to check source hashes, all 18 municipalities, Merrill's eight aldermanic districts, and the ten separate party leaders. Add `--write` to update the county file after review, then rebuild with `python3 -I war_map/tools/build-state-committee.py wi`. All 25 district positions remain occupancy-unknown without a current committee roster or certified results.

For other Wisconsin counties, download the same [state minor-civil-division workbook](https://doa.wi.gov/DIR/Final_Ests_MCD_2026.xlsx) and query the [January](https://services1.arcgis.com/FDsAtKBk8Hy4cAH0/ArcGIS/rest/services/WI_Municipal_Wards_January/FeatureServer/0) and [July](https://services1.arcgis.com/FDsAtKBk8Hy4cAH0/ArcGIS/rest/services/WI_Municipal_Wards_July/FeatureServer/0) 2026 LTSB ward layers with `where=1=1`, `returnGeometry=false`, `outFields=CNTY_NAME,MCD_NAME,CTV,ALDERID`, `orderByFields=OBJECTID`, and offsets of 2,000 until the entire layer is fetched. Save each layer's `features` as a JSON array. The builder accepts the original byte-pinned downloads or the content-equivalent November 28, 2026 re-export; its content hash preserves duplicate records while ignoring JSON whitespace and row order. Run `python3 -I war_map/tools/build-wisconsin-statutory-districts.py --mcd <workbook.xlsx> --january <jan.json> --july <jul.json>` to review eligible counties, then add `--write`. The script requires a matching municipality set in both clerk-submitted snapshots and no multi-county municipality. A municipality over 7,500 qualifies only if it is a city with the same nonzero aldermanic district set in both snapshots. It verifies already generated inventories on later runs. Split municipalities and larger towns or villages need separate county-assignment and combined-ward analysis. The statewide snapshots establish district capacity; update status from a dated committee return or roster separately.

To verify the pinned partial inventories, including Sheboygan's one unknown Town of Sheboygan lower-bound unit and Brown County's separately listed party officers, run `python3 -I war_map/tools/build-wisconsin-statutory-districts.py --mcd <workbook.xlsx> --january <jan.json> --july <jul.json> --write-partial`. The script checks MCD and ward inputs, the exact Sheboygan town population and omission, supplemental citation metadata, the one unknown position, totals, and Brown's officer list; it rejects changes to generated district seats. It also preserves the separately sourced additions in Fond du Lac, Milwaukee, and Portage while checking their GIS-derived district rows. With the official November 28 re-export, it verifies 19 source-derived full inventories and 42 partial baselines. The [town's April 2025 polling-place notice](https://cms5.revize.com/revize/sheboyganwi/Notice%20of%20Location%20and%20Hours%20of%20Polling%20Place%20Spring%20Election%204.1.2025.pdf) and [county April 2026 report](https://www.sheboygancounty.com/home/showpublisheddocument/20818/639112427645300000) do not fix the exact April 15 number of §8.17 ward-group units; the county report labels its results unofficial despite its PDF title. Review any new April 15 evidence before increasing Sheboygan's count or marking a member filled.

Some county sites refuse scripted downloads (Lycoming, Pike, Cambria). Download those files in a browser and pass
the saved path with `--file`.

Electionware reports are PDFs that start "Summary Results" and end each page "Report generated with
Electionware". Set `electionware.url` (the PDF), `electionware.page` (where the county posts it) and, if the
county titles its contests differently, `electionware.contest_pattern` (named groups `seat` and `precinct`,
matched against the title line). Needs `pdftotext` (poppler).

`textreport` settings: `contest_pattern` (named groups `seat`, `precinct`, optional `n`), `any_contest` (any title,
ends the current contest), `end` (a line that ends a contest), `precinct_aliases` (misspelled source titles). The
total column is found by arithmetic, an unreadable numeric line stops the run, and long names that wrap around
their vote line are rebuilt and listed in the output for review.

Clarity contest names differ by county. `clarity.contest_pattern` is a regular expression with named groups
`seat` and `precinct`, matched against the contest name without "(Vote For N)". `clarity.party` ("REP") drops
other parties' rows and treats blank-party choices as write-ins, which is how York and Crawford list named
write-in recipients.

### Names only (`add-holders.mjs`)

When a county file's statuses follow rules documented in its notes, or the Summary CSV leaves out rows a full
re-import would need, add names without touching statuses:

```bash
node war_map/tools/committee/add-holders.mjs york --file war_map/tools/committee/.cache/york/126283-375422-summary.zip --dry-run
```

Each seat already counted as filled gets the next winning ballot candidate by votes. Contests a report prints twice
(summary and precinct sections) are merged when identical and skipped when they differ. Precinct names that differ
from the county file are matched one-to-one with lib/match.mjs. Named write-ins are never
used. A precinct whose filled seats don't line up with the export (no contest, too few ballot candidates, a tie
at the cutoff) is skipped and listed, never guessed.

`clarity.verified: false` means the election ID was copied from an older source and still needs to be
checked against the 2026 primary.

## Cadence

For Kent, Delaware, rerun `python3 -I war_map/tools/import-delaware-kent-ed.py` after comparing its `DISTRICTS` table with the [current state polling list](https://elections.delaware.gov/elections/votinglocations_kent_general.html), the [county party bylaws](https://www.kentrepublicans.com/bylaws), and its `LEADERS` table with the [party district-officer page](https://www.kentrepublicans.com/representative-districts). The script records only the bylaw minimum of three members per ordinary election district; it cannot establish full capacity or vacancies. Its 34 named district officers appear as separately sourced leadership on the state map and do not increase the seat count because an officer may also hold an election-district position. Then run `python3 -I war_map/tools/build-state-committee.py de`.

For Cape May, New Jersey, save the [county election board's 2024–2028 Republican committee roster](https://www.capemaycountyvotes.com/wp-content/uploads/2026/06/2024-2028-Republican-Committee-WEB-FORM.pdf) and run `python3 -I war_map/tools/import-cape-may-nj-roster.py <roster.pdf> --write`. The [party bylaws](https://www.capemaycountyvotes.com/wp-content/uploads/2024/10/CMCRRO-Bylaws-Revised-10-28-24.pdf) set a four-year term, and [N.J.S.A. 19:5-3](https://nj.gov/state/dos-statutes-elections-19-01-09.shtml) sets two positions per party-certified unit. The 2024 primary listed 127 Vote For 2 contests, and the 2026 board roster still uses those election-year units. This supports a full 254-seat **term inventory**: 216 named occupants, 38 occupancy-unknown. The 2026 polling notice changes a Lower Township label; do not transfer the 2024 labels into the next committee term without checking its new party certification. For the chair, save the [state GOP county leadership page](https://www.njgop.org/leadership/counties/) as HTML and run `python3 -I war_map/tools/verify-cape-may-nj-chair.py <page.html>`; add `--write` to update the verified chair.

For New Castle, Delaware, the five county executive voting roles are verified separately from seven Colonial representative-district chair and vice-chair pairs. The countywide district roster remains partial. `import-delaware-new-castle-executive.py` is a legacy four-source importer for an older 12-role file and now fails closed rather than overwriting the 19-role inventory. The live Colonial page checked November 28, 2026 no longer visibly lists its district chairs and vice chairs, so a refreshed public district roster is needed before rebuilding. Recheck the current Northern and Western region pages when refreshing their chairs.

For New Hampshire, save the [state GOP organizational statement](https://nh.gop/organizational-statement/) as HTML and run `python3 -I war_map/tools/verify-new-hampshire-apportionment.py <report.html>`. The pinned 2024 report verifies 480 positions across 14 county and city committee units for the 2025–2026 term. The separate 38 statewide ex-officio positions are not assigned to counties by this report, and the verifier does not claim full county coverage or current occupancy. When the party publishes the next organization report, review its allocations and source edition before updating the county files.

For Vermont, download the Results CSV from the [official 2024 governor contest](https://electionarchive.vermont.gov/contest/160972) and run `python3 -I war_map/tools/import-vermont-2024-governor-capacity.py <results.csv>`; add `--write` to update county files, then rebuild `vt`. The pinned CSV checks all 247 town and city totals against the statewide Scott vote and [party Rule 13(b)](https://vtgop.org/party-rules/). It cross-checks 146 published party delegation sizes, including the separately documented Rutland City discrepancy, and adds rule-supported capacity for the other 101 municipalities. Occupants and additions allowed by Rule 13(c) remain unverified, so county coverage stays partial. Review the new governor result and party rules before using the importer for the 2027 reorganization.

Republican county committee seats are elected in the May primary, in most counties every four years in
the gubernatorial-election year (2026, then 2030). Some county party rules use another cycle; record it in
`cycle_years` once it's confirmed from the rules. Vacancies are filled by appointment at any time.

| When | Run |
|---|---|
| After the primary, and again once the county certifies (about three weeks later) | every county with results |
| Monthly | counties that publish a roster, to pick up appointments |
| Each January | confirm the next primary date with the Department of State; update `cycle_years` |

`build-committee-summary.mjs` computes each county's next committee election from `cycle_years` (4 when unset,
shown on the map as unconfirmed) and current law: the third Tuesday of May in even years (fourth Tuesday of
April in presidential years), with petitions circulating from the 13th through the 10th Tuesday before. It
stops with an error if that rule no longer reproduces the published 2026 calendar.
