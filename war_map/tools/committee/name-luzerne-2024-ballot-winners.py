#!/usr/bin/env python3
"""Name six already-filled Luzerne ballot winners from the county's 2024 PDF.

Usage: python3 -I war_map/tools/committee/name-luzerne-2024-ballot-winners.py RESULTS.pdf [--write]
The county-posted report edition is SHA-pinned. No seat status is changed.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/luzerne.json'
URL = 'https://www.luzernecounty.org/DocumentCenter/View/43924/2024-Primary-Election-Results'
SHA256 = '9a5bc9b78dedb187b84e92cf709cf5d6fb4e5f0f66b05dadadd94b262369f1b9'
CHECKED = '2026-11-28'

WINNERS = {
    'Laflin Boro': (('Christi Paul', 82),),
    'Luzerne Boro': (('Joanna Martin', 157),),
    'Wilkes-Barre Township Ward 01': (('Gary J Polakoski', 97), ('Robert J Katarsky', 68)),
    'Wilkes-Barre Township Ward 02': (('Billy Pickett', 99), ('Billie C Fink Jr', 98)),
}


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Luzerne result PDF edition changed; review before import')
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    for unit, winners in WINNERS.items():
        heading = 'Member of the Republican County Committee for ' + unit
        # The report wraps both borough headings and township ward headings.
        pattern = re.escape(heading).replace(r'\ ', r'\s+')
        matches = list(re.finditer(pattern, text))
        if len(matches) != 1:
            raise ValueError(f'{unit}: contest missing or duplicated')
        start = matches[0].end()
        next_contest = text.find('Member of the Republican County Committee for ', start)
        block = text[start:next_contest if next_contest != -1 else None]
        ballot = block.split('Candidate', 1)[1].split('Total Votes', 1)[0]
        for name, votes in winners:
            if not re.search(r'^' + re.escape(name) + r'\s+REP\s+\d+\s+\d+\s+\d+\s+' + str(votes) + r'\s*$', ballot, re.M):
                raise ValueError(f'{unit}: winner/vote row changed for {name}')


def update(doc):
    if doc['county'] != 'Luzerne' or doc['totals']['seats'] != 372:
        raise ValueError('Luzerne inventory changed')
    source = next((s for s in doc['sources'] if s['url'] == URL and s['type'] == 'results'), None)
    if not source:
        raise ValueError('County result source missing')
    source['sha256'] = SHA256
    precincts = {p['name']: p for p in doc['precincts']}
    named = 0
    for unit, winners in WINNERS.items():
        seats = [s for s in precincts[unit]['seats'] if s['status'] == 'filled']
        if len(seats) != len(winners) or any(s.get('holder') not in (None, n[0]) for s, n in zip(seats, winners)):
            raise ValueError(f'{unit}: existing seat evidence conflicts')
        for seat, (name, _) in zip(seats, winners):
            named += not bool(seat.get('holder'))
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    sentence = (' Six previously unnamed filled ballot winners in Laflin, Luzerne Borough '
                'and Wilkes-Barre Township Wards 01–02 are named from the county-posted '
                '2024 results report. This source does not verify current occupancy.')
    if sentence not in doc['notes']:
        doc['notes'] += sentence
    return doc, named


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.results)
    doc, named = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print(f'Luzerne: {named} already-filled ballot winners named')


if __name__ == '__main__':
    main()
