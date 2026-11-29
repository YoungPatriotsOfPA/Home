#!/usr/bin/env python3
"""Name Venango PA's 15 already-counted 2024 GOP committee ballot candidates.

Usage: python3 -I war_map/tools/committee/name-venango-2024-ballot.py RESULTS.pdf [--write]
The county official results PDF is SHA-pinned. Write-in recipients remain
unknown because the report does not prove their qualification or acceptance.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/venango.json'
URL = ('https://www.venangocountypa.gov/Documents/Government/Voters%20and%20Elections/'
       'Election%20Results%20Archive/2024%20Generl%20Primary%20Summary%20Report%20with%20write-ins.pdf')
SHA256 = '52560ab9f68a9bde346a896a08bc9254e0807f9afaa1216a9a16c1cbfbac2e9e'
CHECKED = '2026-11-28'
HEADING = re.compile(r'^REP Committee (Man|Woman) (.+)$', re.M)
CANDIDATE = re.compile(r"^([A-Z][A-Z .'-]+?)\s{2,}(\d+)\s+\d+(?:\.\d+)?%", re.M)


def official_candidates(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Venango official PDF edition changed; review it before updating')
    content = subprocess.check_output(['pdftotext', '-layout', str(pdf), '-'], text=True)
    headings = list(HEADING.finditer(content))
    if len(headings) != 88:
        raise ValueError(f'Expected 88 sex-specific contests; found {len(headings)}')
    contests = {}
    for index, match in enumerate(headings):
        block = content[match.end():headings[index + 1].start() if index + 1 < len(headings) else None]
        if 'Vote For 1' not in block:
            raise ValueError(f'{match.group(0)}: missing allocation')
        ballot = block.split('Write-In Totals', 1)[0]
        key = (match.group(2), 'Committee ' + match.group(1))
        if key in contests:
            raise ValueError(f'{key}: duplicate contest')
        contests[key] = [(name.strip(), int(votes)) for name, votes in CANDIDATE.findall(ballot)]
    if len(contests) != 88 or sum(map(len, contests.values())) != 15:
        raise ValueError('Venango contest or ballot-candidate count changed')
    return contests


def update(document, contests):
    if document['county'] != 'Venango' or document['as_of'] != '2024-05-30':
        raise ValueError('Venango base evidence changed')
    if document['totals'] != {'precincts': 44, 'seats': 88, 'filled': 15,
                              'empty': 6, 'empty_no_filer': 0, 'unknown': 67}:
        raise ValueError('Venango seat totals changed')
    source = next((item for item in document['sources'] if item['url'] == URL), None)
    if not source or source['type'] != 'results':
        raise ValueError('Venango official results source missing')
    source['sha256'] = SHA256
    keys = {(p['name'], seat['seat']) for p in document['precincts'] for seat in p['seats']}
    if keys != set(contests):
        raise ValueError('Venango source and county seat keys differ')
    named = 0
    for precinct in document['precincts']:
        for seat in precinct['seats']:
            candidates = contests[(precinct['name'], seat['seat'])]
            if len(candidates) != (seat['status'] == 'filled'):
                raise ValueError(f"{precinct['name']} {seat['seat']}: ballot and status differ")
            if candidates:
                name, votes = candidates[0]
                if votes < 1 or seat.get('holder') not in (None, name):
                    raise ValueError(f"{precinct['name']} {seat['seat']}: conflicting candidate")
                seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
                named += 1
    if named != 15:
        raise ValueError('Venango named-seat count changed')
    document['checked_at'] = CHECKED
    note = (' The 15 filled ballot-candidate seats are named from the SHA-pinned '
            '2024 official report. The election result does not verify present-day occupancy.')
    if note not in document['notes']:
        document['notes'] += note
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    document = update(json.loads(COUNTY.read_text()), official_candidates(args.results))
    if args.write:
        COUNTY.write_text(json.dumps(document, indent=2, ensure_ascii=False) + '\n')
    print('Venango: 88 contests, 88 seats, 15 named ballot candidates verified')


if __name__ == '__main__':
    main()
