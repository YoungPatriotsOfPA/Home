#!/usr/bin/env python3
"""Verify Sullivan and Roane GOP roster snapshots against partial CEC inventories.

Usage: python3 -I war_map/tools/verify-tennessee-sullivan-roane.py SULLIVAN.html STATE-SEC.html ROANE.html

Save the public party page and state party SEC page before running. Changed
hashes require reviewing both pages and updating the inventory deliberately.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'states/tn/committee/sullivan-county.json'
ROANE_DATA = ROOT / 'states/tn/committee/roane-county.json'
ABOUT_SHA = '6a882ea53461f9214e553d3fa60f1660dfd593669434294ce9dcc9d7a9e57287'
SEC_SHA = '0840f0cb11de024063127bd502670cd2ea5d2b871ef0f159629bf10d1283ad4d'
ROANE_SHA = 'e1271a1284ea8b0c4d09c0c6ef5f754200247df48e8d219227d710a8bf2a4751'
ABOUT_NAMES = (
    'Keith Parker', 'Jamie Fuller', 'Dwight King', 'Sheena Ramsey Tinsley',
    'Chuck Pyne', 'Miriam Thompson', 'Jane Thomas', 'LeAnn Crawford',
    'Linda D. Buckles', 'Dan Bolton', 'Leslie Lynch',
)
ROLES = (
    'Chairman', 'Vice-Chair', '2nd-Vice Chair', 'Treasurer', 'Vice-Treasurer',
    'Secretary', 'Corresponding Secretary', 'Immediate Past Chair',
    'State Executive Committeewoman, District 4',
    'State Executive Committeeman, District 4',
    "President, Tennessee Federated Republican Women's Club",
)
ROANE_NAMES = ('Lisa Joseph', 'Kirk Gaertner', 'Tara Carter', 'Winston Leslie', 'Lucinda Sheth')
ROANE_ROLES = ('Chairwoman', 'Vice Chair', 'Treasurer', 'Vice Treasurer', 'Secretary')


def check(path, digest):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest, f'Source changed: {path}'
    return raw.decode('utf-8', errors='replace')


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    about = check(sys.argv[1], ABOUT_SHA)
    sec = check(sys.argv[2], SEC_SHA)
    roane = check(sys.argv[3], ROANE_SHA)
    assert all(name in about for name in ABOUT_NAMES), 'Party roster changed'
    assert all(name in sec for name in ('Linda D. Buckles', 'Dan Bolton')), 'State roster changed'
    data = json.loads(DATA.read_text())
    assert data['coverage'] == 'partial'
    assert [s['seat'] for p in data['precincts'] for s in p['seats']] == list(ROLES)
    assert all(s['status'] == 'filled' for p in data['precincts'] for s in p['seats'])
    assert data['totals'] == {'precincts': 1, 'seats': 11, 'filled': 11,
                              'empty': 0, 'empty_no_filer': 0, 'unknown': 0}
    print('Sullivan County: eleven sourced filled roles; county inventory remains partial')
    assert all(name in roane for name in ROANE_NAMES), 'Roane party roster changed'
    data = json.loads(ROANE_DATA.read_text())
    assert data['coverage'] == 'partial'
    assert [s['seat'] for p in data['precincts'] for s in p['seats']] == list(ROANE_ROLES)
    assert all(s['status'] == 'filled' for p in data['precincts'] for s in p['seats'])
    assert data['totals'] == {'precincts': 1, 'seats': 5, 'filled': 5,
                              'empty': 0, 'empty_no_filer': 0, 'unknown': 0}
    print('Roane County: five sourced filled roles; county inventory remains partial')


if __name__ == '__main__':
    main()
