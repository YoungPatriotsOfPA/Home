#!/usr/bin/env python3
"""Verify Florence County's 2026 town set against its statutory seat inventory.

Download the cited official April 7, 2026 results PDF and run:
  python3 -I war_map/tools/verify-florence-wi-districts.py report.pdf
Recheck Wisconsin law and county population for later cycles. Election returns
for other offices do not identify party committee members or vacancies.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/wi/committee/florence-county.json'
SHA256 = '5d91fc7c2d45a2045a6ed8718d0c7cfb611caf07f11b01398e0e9bcff8ccc29a'
TOWNS = ('Aurora', 'Commonwealth', 'Fence', 'Fern', 'Florence', 'Homestead', 'Long Lake', 'Tipler')


def verify(pdf):
    actual = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if actual != SHA256:
        raise ValueError(f'Florence County report SHA-256 changed: {actual}')
    body = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], check=True,
                          text=True, capture_output=True).stdout
    first_page = body.split('\f')[0]
    if 'TABULAR STATEMENT OF VOTES CAST - APRIL 7, 2026 SPRING ELECTION' not in first_page:
        raise ValueError('Florence official report heading changed')
    table = first_page.split('JUDICIAL', 1)[0]
    for town in TOWNS:
        if not re.search(r'\b' + re.escape(town) + r'\b', table):
            raise ValueError(f'Florence town absent from 2026 result header: {town}')
    county = json.loads(COUNTY.read_text())
    if tuple(row['name'] for row in county['precincts']) != tuple(f'Town of {town}' for town in TOWNS):
        raise ValueError('Florence town inventory differs from official report')
    if county['totals'] != {'precincts': 8, 'seats': 8, 'filled': 0, 'empty': 0,
                            'empty_no_filer': 0, 'unknown': 8} or county['coverage'] != 'full':
        raise ValueError('Florence seat totals or coverage changed')
    if any(row['seats'] != [{'seat': 'Election-district committeeman or committeewoman',
                            'status': 'unknown'}] for row in county['precincts']):
        raise ValueError('Florence occupancy changed without committee evidence')
    print('Florence County: 8 towns match the pinned 2026 county report; occupants unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: verify-florence-wi-districts.py report.pdf')
    verify(Path(sys.argv[1]))
