#!/usr/bin/env python3
"""Name Wyoming PA's 23 already-counted 2024 GOP committee ballot candidates.

Usage: python3 -I war_map/tools/committee/name-wyoming-2024-ballot.py RESULTS.pdf [--write]
The county PDF edition is SHA-pinned. Write-in totals do not identify accepted
committee members; only printed candidates with votes are named here.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/wyoming.json'
URL = 'https://wyomingcountypa.gov/wp-content/uploads/2024-OFFICIAL-Presidential-primary.pdf'
SHA256 = '6fca1e03be19ec7111cfa3074a8bca53832b5b20800462674284763eff7c0b5d'
CHECKED = '2026-11-28'
CANDIDATE = re.compile(r"^\s*([A-Z][A-Z .'-]+?)\s{2,}(\d+)\s{2,}\S", re.M)


def official_candidates(pdf, districts):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Wyoming official PDF edition changed; review it before updating')
    text = subprocess.check_output(['pdftotext', '-layout', str(pdf), '-'], text=True)
    if text.count('REPUBLICAN COMMITTEE') != 1:
        raise ValueError('Republican committee section is missing or duplicated')
    section = text.split('REPUBLICAN COMMITTEE', 1)[1].replace('\f', '\n')
    starts = []
    for district in districts:
        match = re.search(r'^' + re.escape(district) + r'\s{2,}', section, re.M)
        if not match:
            raise ValueError(f'{district}: missing from official report')
        starts.append((match.start(), district))
    starts.sort()
    if len(starts) != 28 or len({name for _, name in starts}) != 28:
        raise ValueError('Wyoming precinct list changed')
    parsed = {}
    for index, (start, district) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(section)
        block = section[start + len(district):end]
        candidates = [(name.strip(), int(votes)) for name, votes in CANDIDATE.findall(block)
                      if name.strip() not in ('Votes', 'Totals')]
        parsed[district] = candidates
    if sum(len(candidates) for candidates in parsed.values()) != 23:
        raise ValueError('Expected 23 printed committee candidates')
    return parsed


def update(document, parsed):
    if document['county'] != 'Wyoming' or document['as_of'] != '2024-06-10':
        raise ValueError('Wyoming base evidence changed')
    if document['totals'] != {'precincts': 28, 'seats': 56, 'filled': 23,
                              'empty': 0, 'empty_no_filer': 0, 'unknown': 33}:
        raise ValueError('Wyoming seat totals changed')
    source = next((item for item in document['sources'] if item['url'] == URL), None)
    if not source or source['type'] != 'results':
        raise ValueError('Wyoming official results source missing')
    source['sha256'] = SHA256
    if set(parsed) != {p['name'] for p in document['precincts']}:
        raise ValueError('Wyoming source and county precincts differ')
    count = 0
    for precinct in document['precincts']:
        candidates = parsed[precinct['name']]
        filled = [seat for seat in precinct['seats'] if seat['status'] == 'filled']
        if len(filled) != len(candidates):
            raise ValueError(f"{precinct['name']}: ballot and filled-seat counts differ")
        for seat, (name, votes) in zip(filled, candidates):
            if votes < 1 or seat.get('holder') not in (None, name):
                raise ValueError(f"{precinct['name']}: conflicting or zero-vote candidate")
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
            count += 1
    if count != 23:
        raise ValueError('Wyoming named-seat count changed')
    document['checked_at'] = CHECKED
    note = (' The 23 filled ballot-candidate seats are named from the SHA-pinned '
            '2024 official report. The election result does not verify present-day occupancy.')
    if note not in document['notes']:
        document['notes'] += note
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    document = json.loads(COUNTY.read_text())
    parsed = official_candidates(args.results, [p['name'] for p in document['precincts']])
    document = update(document, parsed)
    if args.write:
        COUNTY.write_text(json.dumps(document, indent=2, ensure_ascii=False) + '\n')
    print('Wyoming: 28 precincts, 56 positions, 23 named ballot candidates verified')


if __name__ == '__main__':
    main()
