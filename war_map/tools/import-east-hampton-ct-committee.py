#!/usr/bin/env python3
"""Add East Hampton's 2026 RTC allocation to the partial River Valley record.

Usage: python3 -I war_map/tools/import-east-hampton-ct-committee.py NOTICE.pdf
Download the town clerk's public notice at SOURCE_URL. Endorsements are not
election results or evidence of current occupancy.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/ct/committee/lower-connecticut-river-valley-planning-region.json'
SOURCE_URL = 'https://www.easthamptonct.gov/DocumentCenter/View/6012/Legal-Notice---Republican-Town-Committee-2026-PDF'
SOURCE_SHA = 'f0a7c1497555cd3d0fc1d414a62f61e074a5305159d46584236bbfac62f6da3a'
UNIT_NAME = 'East Hampton Republican Town Committee at-large'
NOTE = ('The East Hampton Town Clerk 2026 notice specifies 48 at-large positions '
        'and 24 party-endorsed candidates. A March 3 primary was conditional on '
        'opposing filings. The notice does not certify winners or current members, '
        'so all 48 positions remain unknown; unendorsed positions are not vacancies.')


def main(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError('East Hampton notice changed; inspect the source before updating')
    text = ' '.join(subprocess.check_output(
        ['pdftotext', '-layout', str(path), '-'], text=True).split())
    if not (re.search(r'24 Republican party-endorsed candidates for the town of East Hampton', text)
            and re.search(r'number of Town Committee Members to be elected, under party rules, is 48', text)
            and 'Patricia Burnham' in text):
        raise ValueError('Expected town clerk allocation not found')
    data = json.loads(TARGET.read_text())
    units = [p for p in data['precincts'] if p['name'] == UNIT_NAME]
    if not units:
        assert data['totals']['seats'] == 203, 'Unexpected baseline; inspect before importing'
        data['precincts'].append({'name': UNIT_NAME, 'seats': [
            {'seat': f'Member {i}', 'status': 'unknown'} for i in range(1, 49)]})
        data['sources'].append({
            'url': SOURCE_URL,
            'title': 'East Hampton Town Clerk 2026 legal notice: 48 Republican town committee at-large positions, 24 endorsed candidates',
            'type': 'candidate_listing', 'as_of': '2026-11-28', 'sha256': SOURCE_SHA})
        data['totals']['precincts'] += 1
        data['totals']['seats'] += 48
        data['totals']['unknown'] += 48
        data['coverage_note'] = ('Clinton, Durham, East Hampton, Essex, Killingworth, and Old Saybrook '
                                 'town committee allocations are inventoried (35, 40, 48, 35, 45, and 48 '
                                 'positions). Other Lower Connecticut River Valley towns are not included.')
        data['notes'] += ' ' + NOTE
        TARGET.write_text(json.dumps(data, indent=2) + '\n')
    else:
        assert len(units) == 1 and len(units[0]['seats']) == 48
        assert data['totals']['seats'] == 251 and data['totals']['unknown'] == 251
        assert sum(s['url'] == SOURCE_URL for s in data['sources']) == 1
        assert data['notes'].count(NOTE) == 1
    print('East Hampton CT: 48 allocated positions, occupancy unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: import-east-hampton-ct-committee.py NOTICE.pdf')
    main(Path(sys.argv[1]))
