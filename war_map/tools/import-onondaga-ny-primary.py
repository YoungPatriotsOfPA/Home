#!/usr/bin/env python3
"""Verify or import Onondaga's two contested 2026 GOP committee winners.

Save the BOE-linked official Election Book PDF, then run this script with its
path. The exact source edition is pinned by SHA-256. The other 448 districts'
occupancy and the full county party allocation remain unverified.
"""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'states/ny/committee/onondaga-county.json'
SOURCE_URL = ('https://hubdocs.blob.core.windows.net/docs/ongov/rec/63898/'
              'attachments/2026%20June%20Primary.pdf')
SOURCE_SHA = 'e410ae979e6ce9527fe6783c86b466a2741b3bdfe1faf1f5e829bfc634813b3a'
CANDIDATES = ('Deborah A. Grenier', 'Nicholas Peter Palladino, Jr.',
              'Michael G. Penoyer')


def winners(pdf):
    actual_sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if actual_sha != SOURCE_SHA:
        raise ValueError(f'Unexpected Election Book edition: {actual_sha}')
    document = subprocess.run(['pdftotext', '-layout', str(pdf), '-'],
                              check=True, capture_output=True, text=True).stdout
    if 'The Election Book' not in document or \
       'Onondaga County Board of Elections' not in document or \
       'Primary Election 2026' not in document:
        raise ValueError('Expected Onondaga BOE 2026 primary Election Book')
    heading = re.search(
        r'MEMBER OF REPUBLICAN COUNTY COMMITTEE-TOWN OF POMPEY DIST\. 6 '
        r'\(REP\) - VOTE FOR 2(?P<body>.*?)8/20/26\s+12:17 pm\s+Page 30 of 32',
        document, re.S)
    if not heading:
        raise ValueError('Pompey District 6 contest or source date changed')
    body = heading['body']
    if any(body.count(name.upper()) != 1 for name in CANDIDATES):
        raise ValueError('Pompey candidate roster changed')
    row = re.search(r'^POMPEY\s+06\s+60\s+(\d+)\s+(\d+)\s+(\d+)\s+0\s+12$',
                    body, re.M)
    if not row:
        raise ValueError('Pompey vote row changed')
    votes = tuple(map(int, row.groups()))
    if votes != (14, 18, 16):
        raise ValueError(f'Pompey vote totals changed: {votes}')
    return [name for name, _ in sorted(zip(CANDIDATES, votes),
                                       key=lambda item: item[1], reverse=True)[:2]]


def reconcile(pdf, checked_at, write):
    checked = date.fromisoformat(checked_at)
    if not date(2026, 8, 20) <= checked <= date.today():
        raise ValueError('Check date must be between source publication and today')
    elected = winners(pdf)
    county = json.loads(OUTPUT.read_text())
    source = next((item for item in county['sources'] if item['url'] == SOURCE_URL), None)
    if source is None or source.get('sha256') != SOURCE_SHA:
        raise ValueError('County file lacks matching pinned source record')
    matches = [p for p in county['precincts'] if p['name'] == 'Town of Pompey ED 6']
    if len(matches) != 1 or len(matches[0]['seats']) != 2:
        raise ValueError('Expected exactly two Pompey District 6 seat rows')
    seats = matches[0]['seats']
    expected = [dict(seat=f'Member {i}', status='filled', holder=name,
                     source_url=SOURCE_URL, source_checked_at=checked_at)
                for i, name in enumerate(elected, 1)]
    if write:
        for old, new in zip(seats, expected):
            if old.get('status') == 'unknown' and 'holder' not in old:
                continue
            if old.get('status') != 'filled' or old.get('holder') != new['holder'] or \
               old.get('source_url') != SOURCE_URL or \
               date.fromisoformat(old['source_checked_at']) > checked:
                raise ValueError('Existing Pompey seat needs manual review; refusing overwrite')
        matches[0]['seats'] = expected
        county['totals']['filled'] = sum(
            s['status'] == 'filled' for p in county['precincts'] for s in p['seats'])
        county['totals']['unknown'] = sum(
            s['status'] == 'unknown' for p in county['precincts'] for s in p['seats'])
        county['checked_at'] = checked_at
        OUTPUT.write_text(json.dumps(county, indent=1, ensure_ascii=False) + '\n')
    elif seats != expected:
        raise ValueError('Pompey winners differ from pinned Election Book')
    print('Verified Pompey ED 6 winners:', ', '.join(elected))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('election_book_pdf', type=Path)
    parser.add_argument('--checked-at', default='2026-11-28')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    reconcile(args.election_book_pdf, args.checked_at, args.write)


if __name__ == '__main__':
    main()
