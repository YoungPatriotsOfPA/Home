#!/usr/bin/env python3
"""Check the MassGOP local-chair directory and record Nantucket leadership.

Save https://massgop.com/our-party/rtc-chairs/ as HTML, then run this script
with the saved page. Add --write to update the county file. This chair listing
does not establish occupancy of an elected town-committee position.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ma/committee/nantucket-county.json'
URL = 'https://massgop.com/our-party/rtc-chairs/'
SHA256 = '65e7fc901c55146bd2e4d21a6a9167d1282e443232e97ac494dcb115f457fe01'
CHECKED = '2026-11-28'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    raw = args.directory.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError('MassGOP chair directory changed; review before refreshing')
    html = raw.decode('utf-8')
    entries = re.findall(r'<article class="rtc-entry"[^>]*>\s*<h3>([^<]+)</h3>\s*<p class="rtc-chair">([^<]+)</p>', html)
    nantucket = [(place, name) for place, name in entries if place == 'Nantucket']
    if nantucket != [('Nantucket', 'Toby Brown')]:
        raise ValueError(f'Expected one named Nantucket chair, got {nantucket}')
    county = json.loads(COUNTY.read_text())
    if county['county'] != 'Nantucket County' or county['totals'] != {
        'precincts': 1, 'seats': 35, 'filled': 0, 'empty': 0,
        'empty_no_filer': 0, 'unknown': 35,
    }:
        raise ValueError('Nantucket seat inventory changed; reconcile it first')
    leaders = [{'role': 'Nantucket Republican Town Committee Chair',
                'name': 'Toby Brown', 'source_url': URL, 'checked_at': CHECKED}]
    source = {'url': URL,
              'title': 'Massachusetts Republican Party local committee chair directory; Nantucket chair, separate from elected seat inventory',
              'type': 'roster', 'as_of': CHECKED, 'sha256': SHA256}
    note = (' The Massachusetts GOP directory names Toby Brown as Nantucket town '
            'committee chair at the November 28, 2026 check. The directory does '
            'not identify which, if any, of the 35 elected member positions the '
            'chair occupies, so all seat statuses remain unknown.')
    if args.write:
        county['verified_leadership'] = leaders
        county['sources'] = [s for s in county['sources'] if s['url'] != URL] + [source]
        if note not in county['notes']:
            county['notes'] += note
        COUNTY.write_text(json.dumps(county, indent=1) + '\n')
    elif county.get('verified_leadership') != leaders or source not in county['sources'] or note not in county['notes']:
        raise ValueError('Stored Nantucket leadership differs from checked directory')
    print('Nantucket: one named town chair; all 35 elected seat occupants unverified')


if __name__ == '__main__':
    main()
