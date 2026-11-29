#!/usr/bin/env python3
"""Check Rutherford's older local roster against the current Tennessee SEC roster.

Save the two public HTML pages named below and pass their paths. The local
page is a May 2025 snapshot; only four SEC positions have later evidence.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/tn/committee/rutherford-county.json'
LOCAL_URL = 'https://rutherfordgop.org/executive-committee/'
LOCAL_SHA = 'b895a7a2acb3a5a12b17af360a33b1acc212b7265814cd6911f174202c1232c6'
STATE_URL = 'https://tngop.org/state-executive-committee'
STATE_SHA = '0840f0cb11de024063127bd502670cd2ea5d2b871ef0f159629bf10d1283ad4d'
CURRENT = {
    'State Executive Committeeman 13': ('Jon Wayne James', 13),
    'State Executive Committeewoman 13': ('Myra Simons', 13),
    'State Executive Committeeman 14': ('Austin Maxwell', 14),
    'State Executive Committeewoman 14': ('Lynne Davis', 14),
}


def checked(path, expected):
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        raise ValueError(f'{path}: source changed ({actual})')
    return raw.decode('utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('local_html', type=Path)
    parser.add_argument('state_html', type=Path)
    args = parser.parse_args()
    local = checked(args.local_html, LOCAL_SHA)
    state = checked(args.state_html, STATE_SHA)
    if '"dateModified":"2025-05-30T' not in local or \
       'Jim Sandman' not in local or 'Tom Floyd' not in local:
        raise ValueError('Expected dated older Rutherford roster with superseded SEC names')
    for role, (name, district) in CURRENT.items():
        pattern = (r'<h3[^>]*>' + re.escape(name) + r'<span.*?</h3>\s*'
                   r'<p[^>]*>District ' + str(district) + r'<br>')
        if not re.search(pattern, state, re.S):
            raise ValueError(f'State SEC roster changed: {role} {name}')
    county = json.loads(TARGET.read_text())
    if county['as_of'] != '2025-05-30' or county['checked_at'] != '2026-11-28' or \
       county['totals'] != {'precincts': 1, 'seats': 18, 'filled': 18,
                            'empty': 0, 'empty_no_filer': 0, 'unknown': 0}:
        raise ValueError('Rutherford county dates or totals changed')
    sources = {item['url']: item for item in county['sources']}
    if sources[LOCAL_URL].get('sha256') != LOCAL_SHA or \
       sources[LOCAL_URL].get('as_of') != '2025-05-30' or \
       sources[STATE_URL].get('sha256') != STATE_SHA:
        raise ValueError('Rutherford source links differ')
    seats = {seat['seat']: seat for seat in county['precincts'][0]['seats']}
    if len(seats) != 18:
        raise ValueError('Rutherford seat list changed')
    for role, (name, _) in CURRENT.items():
        if seats[role] != {'seat': role, 'status': 'filled', 'holder': name,
                            'source_url': STATE_URL, 'source_checked_at': '2026-11-28'}:
            raise ValueError(f'Rutherford {role} differs from state roster')
    print('Rutherford: 2025 local page dated; four current state SEC members verified')


if __name__ == '__main__':
    main()
