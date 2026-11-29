# Pennsylvania civic records

This independent project indexes all 67 Pennsylvania counties and links to official sources for county government, public spending, and elections. [Explore the site](https://youngpatriotsofpa.github.io/Home/).

## Local preview

Run `python3 -m http.server 8000` in this directory, then open `http://localhost:8000/`. The page requires no build; the local server lets it load the map and JSON files. GitHub Pages publishes the repository root from the `main` branch.

Page-level styles still live in each file, but `theme.css` is loaded last and carries the shared look: navy, gold and cream surfaces, serif headings in Tinos, and Source Sans 3 body text. Change the theme there unless a style is genuinely one page only.

The county shapes come from [PA DCNR GIS](https://www.gis.dcnr.state.pa.us/agsprod/rest/services/base_mapping/counties/MapServer/0). Population figures are the [Census Vintage 2025 county estimates](https://www.census.gov/data/datasets/time-series/demo/popest/2020s-counties-total.html). Governing-body party control is displayed only where a current majority has been checked against the linked sources; other counties are marked unverified. `seed-records.json` holds direct county source links and their verification labels.

## Contributing records

For a correction or a new record, include the county or jurisdiction, a primary-source link, the document date, and the date you checked it. Include the fiscal year and units for financial figures. For legislation, include the chamber, session, bill number, and date of the latest action.

## Account boundary

Pushes to this repository must use the dedicated `YoungPatriotsOfPA/Home` deploy key and the repository-local `YoungPatriotsOfPA` commit identity. Never use a personal GitHub login, token, SSH key, or global Git identity for this repository. The local checkout's pre-push hook rejects any destination other than this repository over SSH. See `AGENTS.md` before making changes with an agent.

## Pennsylvania trends

The [trends page](trends.html) presents state history, demographic measures, vital statistics, and conservation records with direct citations. The research notes in `research/` preserve dates, definitions, and comparability cautions for review.

The site badge and banner under `assets/` were supplied for this project. The MIT license covers the code and structured data, not those images; image rights remain with their respective owners.

## County data

- `county-work-affordability.json`: 2024 ACS five-year county income, rent burden, and 30-minute-plus commute estimates. It preserves denominators and available 90% component margins of error. Percentages derived from multiple survey estimates do not yet have computed margins of error.
- `pa-legislators.json`: current PA General Assembly House and Senate rosters mapped to counties. Districts can split counties; use the official address lookup to identify a resident’s specific members.
- `legislators.html` and `legislators.js`: searchable state member directory with a vote-choice comparison, sampled member-level floor votes, and social links published on official member profiles. Public statements are not yet indexed.
- `pa-rollcalls.json`: a dated sample of the ten most recent House and ten most recent Senate floor roll calls visible November 28, 2026, plus two House votes on HB 2023. Each record includes an official roll-call URL and a choice for every district. This is not a complete voting history.
- `pa-member-social.json`: links listed on each member's official General Assembly profile, checked November 28, 2026. An absent link means that source did not list one when checked. Run `node tools/check-legislators.mjs` after editing either data file.
- `docket-expanded.json`: dated public meeting listings and tracked state bills. Meeting listings and bill actions are separate from verified scheduled votes.

The county map offers population, income, and verified county leadership layers. Population estimates and ACS income come from different years and should not be combined as a single-year measure.

## U.S. Legislature Atlas

[Choose a state](legislators-us.html) to find its official legislative sources and links to federal member directories. Pennsylvania has the full explorer. Ohio and New Jersey also have shortcuts to selected official tools. Other states can add shortcuts in `legislators-us.js` and point to an explorer once one is ready.

The paths in `us-states.json` were converted from [U.S. Atlas 3, projected state boundaries](https://cdn.jsdelivr.net/npm/us-atlas@3/states-albers-10m.json). The upstream license follows.

> Copyright 2013-2019 Michael Bostock
>
> Permission to use, copy, modify, and/or distribute this software for any purpose
> with or without fee is hereby granted, provided that the above copyright notice
> and this permission notice appear in all copies.
>
> THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
> REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND
> FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
> INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS
> OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER
> TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF
> THIS SOFTWARE.

The atlas links to searchable lawmaker directories for all 50 states. The state explorer data lives in `state-directory/`. Pennsylvania uses its own roster and 30-day X count snapshot. The shared explorer uses [Open States bulk rosters](https://open.pluralpolicy.com/data/legislator-csv/) as its base, and New Jersey uses the Legislature’s own roster. States highlighted on the map include selected bills and member-level floor votes sourced to official records. An absent vote in this sample does not establish how a member voted.

The nationwide X pass records the most recent post observed in public previews for matched accounts. Previews can omit posts, so they do not substantiate complete counts, actual latest posts, or inactivity. Listed accounts without a matched preview still link to their profiles and display an unverified count. The import tools in `tools/` build the roster, preview, and New Jersey records snapshots.


### Refresh observed X activity

Run this from the site checkout. Use a fresh, dated cache folder so every profile retrieved in the batch has a known review date. Pick the last completed calendar day in Eastern time for a new window.

```sh
python3 tools/build-state-x-activity.py /tmp/yp-x-2026-11-29 \
  --state tx --window-end 2026-11-28 --checked-at 2026-11-29 \
  --merge state-directory/x-activity.json --dry-run

python3 tools/build-state-x-activity.py /tmp/yp-x-2026-11-29 \
  --state tx --window-end 2026-11-28 --checked-at 2026-11-29 \
  --merge state-directory/x-activity.json --fetch \
  --output /tmp/yp-x-review.json
```

Repeat `--state` to review several states. Omit `--fetch` to rebuild from saved responses. Compare the candidate JSON with the published file before replacing it, then run `node tools/build-state-coverage.mjs` to update the map. For a new 30-day window, omit `--merge` and scan all applicable states on the same dates before publishing the replacement. Unavailable and protected accounts remain unverified. Full counts require a complete timeline source. Pennsylvania has a separate reviewed snapshot.
