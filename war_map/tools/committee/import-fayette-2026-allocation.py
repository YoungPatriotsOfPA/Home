#!/usr/bin/env python3
"""Verify Fayette PA's 2026 three-per-precinct committee results.

Download the GOP bylaws PDF, the county's 2026 precinct/sample-ballot page,
and the county-linked certified primary Summary CSV ZIP. Run this script with
all three paths. --write rebuilds the county election-time seat inventory;
it does not claim any present-day vacancies.
"""

import argparse
import csv
from html.parser import HTMLParser
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/fayette.json'
BYLAWS_URL = 'https://fayettepagop.com/wp-content/uploads/2026/06/FCRC-by-laws-2026-03.pdf'
BYLAWS_SHA256 = '7b714add698bed3efa2b220a18cf6e33747b173a69eeed90689f38376719bbce'
PRECINCT_URL = 'https://www.fayettecountypa.org/832/NOVEMBER-3-2026-Sample-Ballots-Precinct-'
PRECINCT_SHA256 = '0bbb7a5812d8c1ce5834916c6bbff191951b14d06e94d0ff38dbb74f52b8adf3'
RESULTS_URL = 'https://results.enr.clarityelections.com/PA/Fayette/126353/374669/reports/summary.zip'
RESULTS_SHA256 = 'f2bc3de0b7f40208674c4c31f4e18d0458307baa089cf31b8639380465fdca82'


class BallotLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.href = ''
        self.label = ''
        self.precincts = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.active = True
            self.href = dict(attrs).get('href') or ''
            self.label = ''

    def handle_data(self, data):
        if self.active:
            self.label += data

    def handle_endtag(self, tag):
        if tag == 'a' and self.active:
            label = ' '.join(self.label.split())
            if '/DocumentCenter/View/' in self.href and label and label != 'Printable List of Fayette County Polling Places':
                self.precincts.append(label)
            self.active = False


def result_name(name):
    name = name.replace(' Boro', ' Borough').replace(' Twp.', ' Township')
    if name.startswith('Bullskin Township '):
        name = name.replace('Bullskin Township ', 'Bullskin ', 1)
    return name


def verify_sources(bylaws, precinct_page, results_zip):
    if hashlib.sha256(bylaws.read_bytes()).hexdigest() != BYLAWS_SHA256:
        raise ValueError('Fayette GOP bylaws PDF checksum changed')
    if hashlib.sha256(precinct_page.read_bytes()).hexdigest() != PRECINCT_SHA256:
        raise ValueError('Fayette county precinct page checksum changed')
    if hashlib.sha256(results_zip.read_bytes()).hexdigest() != RESULTS_SHA256:
        raise ValueError('Fayette certified primary results ZIP checksum changed')
    text = subprocess.run(['pdftotext', '-layout', str(bylaws), '-'], check=True,
                          capture_output=True, text=True).stdout
    required = (
        'Each election precinct shall elect up to three (3) members to the County Committee',
        'every fourth (4th) year, coinciding with the gubernatorial election year',
        'If open',
        'up to three appointed positions if no committee members are elected in that precinct',
    )
    if any(phrase not in text for phrase in required):
        raise ValueError('Fayette GOP allocation or appointment language changed')
    page_text = precinct_page.read_text(errors='replace')
    if 'NOVEMBER 3, 2026 Sample Ballots' not in page_text:
        raise ValueError('Fayette 2026 county precinct page heading changed')
    parser = BallotLinks()
    parser.feed(page_text)
    names = parser.precincts
    if len(names) != 66 or len(set(names)) != 66:
        raise ValueError(f'Expected 66 distinct current Fayette precincts, got {len(names)}')
    with zipfile.ZipFile(results_zip) as archive:
        with archive.open('summary.csv') as stream:
            contest_rows = {}
            for row in csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig')):
                if ' Republican Committee Member ' in row['contest name']:
                    contest_rows.setdefault(row['contest name'], []).append(row)
    contests = set(contest_rows)
    if len(contests) != 66 or any(not c.endswith(' Republican Committee Member (Vote For 3)') for c in contests):
        raise ValueError('Certified 2026 Fayette committee contests are not 66 Vote For 3 races')
    result_names = {c.split(' Republican Committee Member ', 1)[0] for c in contests}
    if {result_name(name) for name in names} != result_names:
        raise ValueError('November precinct names differ from May 2026 certified committee contests')
    winners = {}
    zero_vote_open = {}
    for contest, rows in contest_rows.items():
        aggregate_writeins = max((int(row['total votes']) for row in rows
                                  if row['choice name'] == 'Write-in'), default=0)
        filed = [(row['choice name'], int(row['total votes'])) for row in rows
                 if row['party name'] == 'REP']
        ranked = sorted(filed, key=lambda item: -item[1])
        if len(ranked) > 3 and ranked[2][1] == ranked[3][1]:
            raise ValueError(f'Unresolved third-place tie: {contest}')
        clear = [(name, votes) for name, votes in ranked[:3]
                 if votes >= 10 and votes > aggregate_writeins]
        if len({name for name, _ in clear}) != len(clear):
            raise ValueError(f'Unexpected filed-candidate winners: {contest}')
        winners[contest.split(' Republican Committee Member ', 1)[0]] = [
            name for name, _ in sorted(clear, key=lambda item: -item[1])]
        # No write-in votes and every filed candidate is a clear winner means
        # the unused Vote For 3 positions had no winner at this election.
        if aggregate_writeins == 0 and len(clear) == len(filed):
            zero_vote_open[contest.split(' Republican Committee Member ', 1)[0]] = 3 - len(clear)
    if sum(map(len, winners.values())) != 45:
        raise ValueError('Expected 45 unambiguous filed-candidate winners')
    expected_open = {'Redstone Township 2': 1, 'Upper Tyrone Township': 3}
    if {name: count for name, count in zero_vote_open.items() if count} != expected_open:
        raise ValueError(f'Unexpected zero-write-in election vacancies: {zero_vote_open}')
    return names, winners, zero_vote_open


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bylaws_pdf', type=Path)
    ap.add_argument('precinct_html', type=Path)
    ap.add_argument('results_zip', type=Path)
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()
    names, winners, zero_vote_open = verify_sources(args.bylaws_pdf, args.precinct_html, args.results_zip)
    county = json.loads(COUNTY.read_text())
    rows = []
    for name in names:
        clear = winners[result_name(name)]
        seats = [{'seat': f'Member {i}', 'status': 'filled', 'holder': holder}
                 for i, holder in enumerate(clear, 1)]
        seats.extend({'seat': f'Member {i}', 'status': 'empty'}
                     for i in range(len(clear) + 1, len(clear) + zero_vote_open.get(result_name(name), 0) + 1))
        seats.extend({'seat': f'Member {i}', 'status': 'unknown'}
                     for i in range(len(seats) + 1, 4))
        rows.append({'name': name, 'seats': seats})
    filled = sum(len(group) for group in winners.values())
    if not args.write:
        if county['precincts'] != rows:
            raise ValueError('Fayette stored precinct/seat list differs from verified 2026 sources')
        print(f'Fayette verified: {len(names)} precincts, {len(names) * 3} seats, '
              f'{filled} filled, 4 empty at 2026 election, {len(names) * 3 - filled - 4} unknown')
        return
    county.update({
        'method': 'election_results',
        'election': 'May 19, 2026 General Primary; four-year county committee term',
        'as_of': '2026-06-08',
        'checked_at': '2026-11-28',
        'seats_per_precinct': 3,
        'precincts': rows,
        'totals': {'precincts': len(rows), 'seats': len(rows) * 3, 'filled': filled,
                   'empty': 4, 'empty_no_filer': 0, 'unknown': len(rows) * 3 - filled - 4},
        'notes': ('The county GOP bylaws linked from the party site, checked November 28, 2026, '
                  'authorize up to three members elected per precinct in the 2026 gubernatorial '
                  'primary and allow later appointments. This matches the county election notice '
                  'and 2026 certified results, both labeled Vote For 3. All 66 names in the May '
                  'certified committee results match the county November 2026 sample-ballot '
                  'precinct list after standardizing abbreviations. Consolidations preceded '
                  'the primary; the older map inventory has 77 precinct polygons. These 198 '
                  'positions are an authorized capacity list. The certified result establishes '
                  '45 filed-candidate winners with at least ten votes each, all above the '
                  'aggregate write-in vote in their own precinct; those are marked filled as '
                  'of the 2026 election. Certified results report zero write-in votes for '
                  'Redstone Township 2 and Upper Tyrone Township; four unused positions in those '
                  'Vote For 3 contests are empty at the election date. Write-in outcomes and '
                  'subsequent appointments or departures are not verified. The other 149 statuses '
                  'remain unknown, not vacant. Precinct map IDs are omitted because 2026 consolidations and renumbering '
                  'make the older geometries unreliable.'),
    })
    county['sources'] = [s for s in county['sources'] if s['url'] not in (BYLAWS_URL, PRECINCT_URL, RESULTS_URL)]
    county['sources'].extend([
        {'url': BYLAWS_URL, 'title': 'Fayette County Republican Committee current bylaws, Article II §2.3: up to three members elected per precinct every gubernatorial primary',
         'type': 'rules', 'as_of': '2026-11-28', 'sha256': BYLAWS_SHA256},
        {'url': PRECINCT_URL, 'title': 'Fayette County Election Bureau November 2026 sample-ballot precinct list: 66 distinct current precincts',
         'type': 'source_directory', 'as_of': '2026-11-03', 'sha256': PRECINCT_SHA256},
        {'url': RESULTS_URL, 'title': 'Fayette County certified May 19, 2026 primary Summary CSV: 66 Republican committee precinct contests, each Vote For 3',
         'type': 'results', 'as_of': '2026-06-08', 'sha256': RESULTS_SHA256},
    ])
    COUNTY.write_text(json.dumps(county, indent=2) + '\n')
    print(f'Wrote Fayette: {len(rows)} precincts, {len(rows) * 3} seats, '
          f'{filled} filled, 4 empty at 2026 election, {len(rows) * 3 - filled - 4} unknown')


if __name__ == '__main__':
    main()
