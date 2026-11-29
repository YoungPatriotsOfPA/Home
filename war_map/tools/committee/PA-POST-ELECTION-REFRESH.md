# Refresh PA committee data after an election

The 67 county files mix committee elections from different years and later party
roster checks. A county's `checked_at` records when a source was inspected; it
does **not** mean all its seats were verified at that date. A seat's
`source_checked_at` likewise records an inspection date; the linked source's
`as_of` gives the event or roster date when available. An `empty` status
describes the seat at its cited election or dated roster, not necessarily today.

1. Confirm which counties actually elected committee members and the date of
   their relevant election. County terms and cycles differ. Save the official
   notice, certified result, and any dated current roster. The site displays a
   projected next county committee primary date only when the county has both a
   dated committee-election anchor and a cycle confirmed from its party rules.
   Recheck the Department of State's official calendar when it is published;
   the calculated primary and petition dates may change under later law.
   An appointment method or a general primary calendar alone does not establish
   that the county will elect committee members then.
   The Department of State's [2026 primary precinct-returns bulk file](https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/bulk-data/2026-general-primary/er/electionreturns_2026_primary_precinctreturns.txt),
   checked November 28, 2026, has 93,814 rows and only five office codes:
   `GOV`, `LTG`, `USC`, `STH`, and `STS`. It has no county Republican
   committee contests. Use county boards' certified precinct returns for
   those seats; the [state's data page](https://www.pa.gov/agencies/dos/resources/voting-and-elections-resources/voting-and-election-statistics/election-data)
   says official precinct returns are maintained by the county boards.
   The download is a headerless, comma-delimited CSV with 37 fields per row;
   the ninth field (`row[8]`) is the office code. Recheck a new edition with:

   ```bash
   python3 - /path/to/electionreturns_2026_primary_precinctreturns.txt <<'PY'
   import collections, csv, sys
   counts = collections.Counter()
   with open(sys.argv[1], newline='', encoding='utf-8-sig') as source:
       for row in csv.reader(source):
           if len(row) != 37:
               raise ValueError(f'unexpected field count: {len(row)}')
           counts[row[8]] += 1
   print('rows:', sum(counts.values()))
   print('office codes:', sorted(counts.items()))
   PY
   ```
2. Before importing, run the existing complete audit and the refresh queue:

   ```bash
   node war_map/tools/committee/audit.mjs --since 2026-06-01
   node war_map/tools/committee/refresh-queue.mjs --after 2026-05-19
   node war_map/tools/committee/refresh-queue.mjs --after 2026-05-19 --json > /tmp/pa-refresh-queue.json
   ```

   Choose the dates for the election under review. The queue does not decide
   whether a county had an election on the supplied date. It separates dated
   later roster observations, dated results, and old or undated sources that
   were merely rechecked later. It recounts statuses and detects missing or
   future-dated seat evidence links. County-level dated result and roster
   sources are reported separately from seats with individual source links:
   an official county export can support many seats without a URL repeated on
   each one. `Seat links absent` does not mean those seats lack evidence.
   `Coverage: partial` flags a county whose listed seats are a historical or
   incomplete inventory; its county detail remains visible, but those seats
   are excluded from the statewide complete-inventory total.
   No category proves today's occupancy.
3. Update `counties.json` only after confirming the county's current election
   and reporting method. For a supported export, run `run.mjs <county> --file
   <official-export> --dry-run` first. For special formats, use the county
   importer listed in `README.md`. Compare precincts, seat allocation, write-in
   rules, named winners, and source dates before writing.
   For Berks 2026, the county-specific threshold check is repeatable with the
   pinned official report and March 2026 party bylaws:

   ```bash
   python3 -I war_map/tools/committee/verify-berks-2026-threshold.py /path/to/official-results.pdf /path/to/berks-bylaws.pdf
   ```

   Review new source editions and rule changes before changing either digest or
   applying this rule to a later election.
   For Potter 2026, the county's official 46-page summary was publicly indexed,
   but its PDF URL returned 404/403 to direct downloads at the November 28 check.
   The reviewed 64-contest ballot/write-in extract is saved at
   `war_map/tools/evidence/potter-pa-2026-official-committee-contests.json`.
   Reconcile it against a restored official PDF or certified county export, then
   preview and apply its conservative classifications with:

   ```bash
   python3 -I war_map/tools/committee/import-potter-2026-official.py
   python3 -I war_map/tools/committee/import-potter-2026-official.py --write
   ```

   A ballot candidate with more votes than all write-ins is an election-date
   winner. Zero ballot candidates and zero write-ins establish no winner at the
   election, not a current vacancy. All other Potter contests remain unknown
   without a certified qualified write-in winner or later roster.
   For Pike 2026, save the [official county summary](https://www.pikepa.org/Document%20Center/Government/Election%20Office/2026/MAY%2019%202026%20OFFICIAL%20RESULTS.pdf), then verify the pinned report and 63 ballot winners with:

   ```bash
   python3 -I war_map/tools/committee/name-pike-2026-winners.py /path/to/official-results.pdf
   python3 -I war_map/tools/committee/name-pike-2026-winners.py /path/to/official-results.pdf --write
   ```

   The remaining seven positions depend on certified write-in outcomes or a
   later roster. Review a new report edition before changing the pinned hash;
   the named ballot winners describe the June 2026 result, not current occupancy.
   For Allegheny's Bethel Park precincts, save the live
   [party member roll](https://www.bpgop.org/members) as plain page text and
   compare its digest with the pinned November 28, 2026 capture in
   `war_map/tools/evidence/allegheny-bethel-park-roster-2026-11-28.txt`.
   `import-bethel-park-roster.py` checks 33 names and the exact ward/district
   pairs before updating four additional filled seats. Review any changed
   source edition and the party's sex-labeled seat rules before refreshing it:

   ```bash
   python3 -I war_map/tools/committee/import-bethel-park-roster.py
   python3 -I war_map/tools/committee/import-bethel-park-roster.py --write
   ```
4. Keep an unresolved write-in `unknown` without a certified winner or a dated
   roster. `empty_no_filer` means no filed candidate, not an open seat. Do not
   apply one county's write-in threshold to another. A later named roster
   updates only the seats it names; preserve the old county `as_of` for the
   remaining seats.
5. Rebuild and check derived data:

   ```bash
   node war_map/tools/build-committee-summary.mjs
   node war_map/tools/committee/audit.mjs --since 2026-06-01
   node war_map/tools/committee/refresh-queue.mjs --after 2026-05-19
   ```

The queue is deliberately read-only. Its review labels describe evidence work,
not current vacancies or whether a committee position was on a particular
ballot.
