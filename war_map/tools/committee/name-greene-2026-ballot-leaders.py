#!/usr/bin/env python3
"""Name Greene PA's 25 already-counted committee ballot leaders.

Usage: python3 -I war_map/tools/committee/name-greene-2026-ballot-leaders.py RESULTS.html [--write]
The official final 2026 primary page omits candidate sex and write-in totals.
Only the unique top-vote candidate in each contest is attached to an already
filled seat; no second seat is resolved by this script.
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/greene.json'
URL = 'https://greenecountypa.gov/Elections/Default.aspx?PageLayout=SUMMARY&Election=30067'
SHA256 = 'dddfe9f782dcdfb0a45a03b7723316364ddc5e05cb41adafd2a733aef47efb07'
CHECKED = '2026-11-28'
DISTRICTS = {
    'Carmichaels B': 'CARMICHAELS BORO',
    'Center Twp': 'CENTER TOWNSHIP',
    'Cumberland 1': 'CUMBERLAND TOWNSHIP #1',
    'Cumberland 4': 'CUMBERLAND TOWNSHIP #4',
    'Franklin East': 'FRANKLIN TOWNSHIP EAST',
    'Franklin South': 'FRANKLIN TOWNSHIP SOUTH',
    'Gilmore Twp': 'GILMORE TOWNSHIP',
    'Greene Twp': 'GREENE TOWNSHIP',
    'Jefferson 1': 'JEFFERSON TOWNSHIP #1',
    'Jefferson 2': 'JEFFERSON TOWNSHIP #2',
    'Jefferson 3': 'JEFFERSON TOWNSHIP #3',
    'Jefferson 4': 'JEFFERSON TOWNSHIP #4',
    'Monongahela': 'MONONGAHELA TOWNSHIP #1',
    'Morgan Lipp': 'MORGAN TOWNSHIP LIPPENCOTT',
    'Morgan Mather': 'MORGAN TOWNSHIP MATHER',
    'Morris Twp': 'MORRIS TOWNSHIP',
    'Perry Township': 'PERRY TOWNSHIP',
    'Richhill Twp': 'RICHHILL TOWNSHIP',
    'Washington Twp': 'WASHINGTON TOWNSHIP',
    'Wayne East': 'WAYNE TOWNSHIP EAST',
    'Wayne West': 'WAYNE TOWNSHIP WEST',
    'Waynesburg 1': 'WAYNESBURG BORO #1',
    'Waynesburg 2': 'WAYNESBURG BORO #2',
    'Waynesburg 3': 'WAYNESBURG BORO #3',
    'Whiteley Twp': 'WHITELEY TOWNSHIP',
}
BLOCK = re.compile(
    r'<h1>Rep Member Of Republican County Committee (.+?) '
    r'\(Vote for 2\)</h1><h2>Republican</h2><div id=results_module>(.*?)</div>',
    re.S,
)
ROW = re.compile(
    r'title="[\d.]+% of votes received by ([^"]+)".*?'
    r'<td id=republican_2 width=20% align=center><h2 class=percent>.*?</h2></td>'
    r'<td width=15% align=left>(\d+)</td></tr></table>', re.S,
)


def extract(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Greene results HTML does not match pinned final edition')
    page = path.read_text()
    winners = {}
    for district, block in BLOCK.findall(page):
        votes = [(html.unescape(name), int(count)) for name, count in ROW.findall(block)]
        if not votes:
            raise ValueError(f'{district}: no named candidates')
        votes.sort(key=lambda row: row[1], reverse=True)
        if len(votes) > 1 and votes[0][1] == votes[1][1]:
            raise ValueError(f'{district}: highest-vote tie unresolved')
        if votes[0][1] <= 0:
            raise ValueError(f'{district}: zero-vote leader')
        winners[district] = votes[0][0]
    if winners.keys() != DISTRICTS.keys():
        raise ValueError('Expected 25 Greene precinct contests with named ballot leaders')
    return winners


def update(doc, winners):
    if doc['county'] != 'Greene' or doc['election'] != 'May 19, 2026 General Primary':
        raise ValueError('Greene base election changed')
    if doc['totals'] != {'precincts': 42, 'seats': 84, 'filled': 25,
                         'empty': 0, 'empty_no_filer': 41, 'unknown': 18}:
        raise ValueError('Greene seat totals changed')
    source = next((s for s in doc['sources'] if s['url'] == URL), None)
    if source is None or source['type'] != 'results':
        raise ValueError('Greene final results source missing')
    source['sha256'] = SHA256
    precincts = {p['name']: p for p in doc['precincts']}
    if not set(DISTRICTS.values()).issubset(precincts):
        raise ValueError('Greene precinct labels changed')
    for district, name in winners.items():
        seat_list = [s for s in precincts[DISTRICTS[district]]['seats'] if s['status'] == 'filled']
        if len(seat_list) != 1:
            raise ValueError(f'{district}: expected exactly one prefilled seat')
        seat = seat_list[0]
        if seat.get('holder') not in (None, name):
            raise ValueError(f'{district}: conflicting holder')
        seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    note = (' The unique highest-vote candidate in each of the 25 precincts with '
            'a ballot candidate is named from the official final results page. '
            'This election result does not establish current membership or '
            'resolve second-seat eligibility and unpublished write-ins.')
    if note not in doc['notes']:
        doc['notes'] += note
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc = update(json.loads(COUNTY.read_text()), extract(args.results))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Greene: verified 25 precinct ballot leaders')


if __name__ == '__main__':
    main()
