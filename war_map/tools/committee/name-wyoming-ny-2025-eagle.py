#!/usr/bin/env python3
"""Apply Wyoming County, NY's official 2025 Eagle GOP committee result.

Usage: python3 -I war_map/tools/committee/name-wyoming-ny-2025-eagle.py RESULTS.pdf [--write]
Only the two Eagle minimum seats are resolved. The county remains partial.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'states/ny/committee/wyoming-county.json'
URL = 'https://www.wyomingcountyny.gov/DocumentCenter/View/18253/2025-June-Primary-Official-Results'
SHA256 = 'c4a9138c38a972e113bb9219542a26e6db31525e5a9806111a24df623493af9d'
CHECKED = '2026-11-28'


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Wyoming County result PDF changed; review its new edition')
    content = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    section = content.split('Republican Committee for Eagle, Wyoming County (Vote for 2)', 1)[1]
    if not re.search(r'Eagle: reported:\s+1 of 1\s+100\.00%', section):
        raise ValueError('Eagle result is not fully reported')
    expected = {
        'Cheryl Ketchum': 33,
        'Charles A. Barton': 7,
        'Amy Lynn Kaczmarek': 17,
        'Laura Dutton': 37,
        'Write-in': 0,
    }
    for name, votes in expected.items():
        pattern = rf'(?m)^\s*{re.escape(name)}(?: \(REP\))?\s+{votes}\s+'
        if len(re.findall(pattern, section)) != 1:
            raise ValueError(f'Eagle result mismatch: {name}')
    if not (37 > 33 > 17 > 7 > 0):
        raise ValueError('Eagle vote order changed')


def update(doc):
    if doc['county'] != 'Wyoming County' or doc['coverage'] != 'partial':
        raise ValueError('Wyoming County, NY base record changed')
    if doc['totals']['seats'] != 80 or doc['totals']['precincts'] != 40:
        raise ValueError('District minimum changed; review GIS allocation')
    matches = [p for p in doc['precincts'] if p['name'] == 'Eagle 1']
    if len(matches) != 1 or len(matches[0]['seats']) != 2:
        raise ValueError('Eagle district mapping changed')
    seats = matches[0]['seats']
    for seat, holder in zip(seats, ('Laura Dutton', 'Cheryl Ketchum')):
        if seat['status'] not in ('unknown', 'filled') or seat.get('holder') not in (None, holder):
            raise ValueError('Eagle seat evidence conflicts')
        seat.update(status='filled', holder=holder, source_url=URL, source_checked_at=CHECKED)
    source = {
        'url': URL,
        'title': 'Wyoming County 2025 June Primary Official Results: Eagle Republican Committee, vote for two, 1 of 1 reporting',
        'type': 'results',
        'as_of': '2025-06-24',
        'sha256': SHA256,
    }
    if not any(s['url'] == URL for s in doc['sources']):
        doc['sources'].append(source)
    elif source not in doc['sources']:
        raise ValueError('Existing Eagle source metadata differs')
    doc['as_of'] = '2025-06-24'
    doc['checked_at'] = CHECKED
    doc['election'] = 'Dated GIS district minimum and June 24, 2025 Eagle Republican Committee primary'
    doc['totals']['filled'] = 2
    doc['totals']['unknown'] = 78
    note = (' The county\'s official June 2025 primary result establishes Laura Dutton '
            'and Cheryl Ketchum as the two Eagle Republican Committee winners; '
            'Eagle reported 1 of 1 and no write-ins. This is an election snapshot, '
            'not confirmation of November 2026 occupancy. The other districts and '
            'countywide seat allocation remain unverified.')
    if note not in doc['notes']:
        doc['notes'] += note
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.results)
    doc = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Wyoming County, NY: two Eagle 2025 winners verified; county remains partial')


if __name__ == '__main__':
    main()
