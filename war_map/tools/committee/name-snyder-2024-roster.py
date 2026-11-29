#!/usr/bin/env python3
"""Name Snyder committee members from the county-posted, SHA-pinned directory.

Usage: python3 -I war_map/tools/committee/name-snyder-2024-roster.py DIRECTORY.pdf [--write]

The directory was updated May 21, 2024. It documents the 2024–2027 term as
listed then; it does not establish that every member still serves today.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/snyder.json'
URL = 'https://www.snydercounty.org/wp-content/uploads/2024/08/Republican-Committee.Snyder.County.8.16.2024.pdf'
SHA256 = '1afd9b36b4aba055af6e28d78cb0d157625866465eb4337b9d0de13807bc6546'
CHECKED = '2026-11-28'
MEMBERS = {
    'Adams Twp': ['Robert Norman'],
    'Beaver Township': ['Tami Mattern'],
    'Beavertown Borough': ['Patricia Saylor', 'Linda Snook'],
    'Center Township': ['Stephanie Wolf', 'Brian Black'],
    'Chapman Township': ['Heath Brosius', 'Harold Meiser'],
    'Franklin Township': ['Karl Zerbe', 'Stacey Zerbe'],
    'Freeburg Borough': ['Richard (Bud) Bickhart'],
    'Jackson Township': ['David Park', 'Charles Steininger III'],
    'McClure Borough': ['Andrew Benner', 'Lee Knepp'],
    'Middleburg Borough': ['Sylvia Herbster'],
    'Middlecreek Township': ['Jeffrey Mitchell', 'Mark Harris'],
    'Monroe Township #2': ['Ryan Mack', 'Edris Gold'],
    'Penn Township #1': ['Bruce Teats Jr', 'Mark Strawser'],
    'Perry Township': ['Jeremy Norman'],
    'Selinsgrove Borough #1': ['Alex Donchat'],
    'Selinsgrove Borough #2': ['Ben Reichley'],
    'Selinsgrove Borough #3': ['Michael Bolig'],
    'Shamokin Dam Borough': ['Timothy Gill', 'Karen Roberts'],
    'Spring Township': ['Deborah Kline', 'John Zechman'],
    'Union Township': ['Joseph Kantz', 'Jeffery Scheaffer'],
    'Washington Township': ['Brian Fuller', 'Nicholas Gingrich'],
    'West Beaver Township': ['Wyatt Wagner', 'John Snook'],
}


def verify_directory(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Snyder directory SHA-256 differs from reviewed edition')
    extracted = subprocess.check_output(['pdftotext', '-raw', str(path), '-'], text=True)
    text = re.sub(r'\s+', ' ', extracted)
    if not all(marker in text for marker in (
            'SNYDER COUNTY REPUBLICAN COMMITTEE', 'MEMBERSHIP DIRECTORY',
            '2024-2027', 'Updated 5/21/2024')):
        raise ValueError('Snyder directory header or date differs')
    for district, names in MEMBERS.items():
        for name in names:
            if text.count(f'{name} {district}') != 1:
                raise ValueError(f'Expected one directory entry for {name}, {district}')


def update(doc):
    if doc['county'] != 'Snyder' or doc['method'] != 'roster' or doc['as_of'] != '2024-05-21':
        raise ValueError('Snyder county base evidence changed')
    if doc['totals'] != {'precincts': 25, 'seats': 50, 'filled': 36, 'empty': 14,
                         'empty_no_filer': 0, 'unknown': 0}:
        raise ValueError('Snyder county seat totals changed')
    source = next((item for item in doc['sources'] if item['url'] == URL), None)
    if not source or source['type'] != 'roster':
        raise ValueError('Snyder directory source missing')
    source['sha256'] = SHA256
    by_district = {p['name']: p for p in doc['precincts']}
    if len(by_district) != 25 or sum(map(len, MEMBERS.values())) != 36:
        raise ValueError('Snyder district or directory count changed')
    for district, names in MEMBERS.items():
        seats = by_district[district]['seats']
        filled = [seat for seat in seats if seat['status'] == 'filled']
        if len(filled) != len(names):
            raise ValueError(f'{district}: filled-seat count changed')
        for seat, name in zip(filled, names):
            if seat.get('holder') not in (None, name):
                raise ValueError(f'{district}: existing holder conflicts with directory')
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    extra = (' All 36 members listed in the SHA-pinned county-posted directory are named; '
             'the source was updated May 21, 2024, and does not verify subsequent '
             'appointments, resignations, or present-day membership.')
    if extra not in doc['notes']:
        doc['notes'] += extra
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_directory(args.directory)
    doc = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Snyder: 36 directory members verified; source updated 2024-05-21')


if __name__ == '__main__':
    main()
