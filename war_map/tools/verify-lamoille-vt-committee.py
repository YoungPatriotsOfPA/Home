#!/usr/bin/env python3
"""Check the four required Lamoille GOP officers against a pinned public HTML page.

Usage: python3 -I war_map/tools/verify-lamoille-vt-committee.py /path/to/contact.html
The snapshot is the 2026-11-28 response from https://www.lamoillerepublicans.com/contact.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/vt/committee/lamoille-county.json'
EXPECTED = {
    'Lynn LaFleur': 'Member serving as county chair',
    'Susanna Burnham': 'Member serving as county vice chair',
    'Rob Roper': 'Member serving as county secretary',
    'Charles Burnham': 'Member serving as county treasurer',
}


def main(path):
    snapshot = Path(path).read_bytes()
    doc = json.loads(COUNTY.read_text())
    source = doc['sources'][0]
    if hashlib.sha256(snapshot).hexdigest() != source['sha256']:
        raise ValueError('Lamoille party-page snapshot changed')
    html = snapshot.decode('utf-8')
    if any(html.count(name) != 1 for name in (*EXPECTED, 'Rebecca Pitre')):
        raise ValueError('Expected party-listed officer names missing or duplicated')
    precincts = doc['precincts']
    if len(precincts) != 1 or [s['seat'] for s in precincts[0]['seats']] != list(EXPECTED.values()):
        raise ValueError('Four required roles changed')
    if any(s['status'] != 'filled' for s in precincts[0]['seats']):
        raise ValueError('Officers must match the source roster')
    if doc['coverage'] != 'partial' or doc['totals'] != {
        'precincts': 1, 'seats': 4, 'filled': 4, 'empty': 0,
        'empty_no_filer': 0, 'unknown': 0,
    }:
        raise ValueError('Lamoille partial totals changed')
    print('Lamoille VT: four party-listed required officers verified; county delegate capacity unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Pass the pinned county party HTML snapshot')
    main(sys.argv[1])
