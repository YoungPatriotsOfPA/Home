#!/usr/bin/env python3
"""Check a pinned Bennington GOP contact roster and its partial county record.

Usage: python3 -I war_map/tools/verify-bennington-vt-committee.py /path/to/contact.html
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/vt/committee/bennington-county.json'
NAMES = ['Joe Gervais', 'Wendy Bucchieri', 'Clark Adams', 'Eric Salat', 'Teddy Hopkins']
LABELS = [
    'Bennington County Republican Committee leadership',
    'Arlington Republican town committee',
    'Bennington Republican town committee',
    'Manchester Republican town committee',
    'Readsboro Republican town committee',
]


def main(path):
    snapshot = Path(path).read_bytes()
    doc = json.loads(COUNTY.read_text())
    if hashlib.sha256(snapshot).hexdigest() != doc['sources'][0]['sha256']:
        raise ValueError('Bennington party-page snapshot changed')
    html = snapshot.decode('utf-8')
    if any(html.count(name) != 1 for name in NAMES):
        raise ValueError('Expected party-listed officer names missing or duplicated')
    if [p['name'] for p in doc['precincts']] != LABELS:
        raise ValueError('Town or county office labels changed')
    if any(len(p['seats']) != 1 or p['seats'][0]['status'] != 'filled' for p in doc['precincts']):
        raise ValueError('One verified filled officer position expected per listed unit')
    if doc['coverage'] != 'partial' or doc['totals'] != {
        'precincts': 5, 'seats': 5, 'filled': 5, 'empty': 0,
        'empty_no_filer': 0, 'unknown': 0,
    }:
        raise ValueError('Bennington partial totals changed')
    print('Bennington VT: county chair and four distinct town chairs verified; county capacity unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Pass the pinned county party HTML snapshot')
    main(sys.argv[1])
