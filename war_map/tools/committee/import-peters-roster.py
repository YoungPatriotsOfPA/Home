#!/usr/bin/env python3
"""Add positive Peters Township roster matches to Washington County PA.

Download https://ptgop.com/app.js, inspect the roll call, then run:

  python3 -I war_map/tools/committee/import-peters-roster.py app.js
  python3 -I war_map/tools/committee/import-peters-roster.py app.js --write

The party page is undated. This importer verifies four named members in
Peters C1-C3 against the current county inventory; it does not infer a
sex-specific current vacancy from its A2 "Vacant" label. Re-running it against
the same pinned script is idempotent.
"""

import argparse
import ast
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/washington.json'
SCRIPT_URL = 'https://ptgop.com/app.js'
PAGE_URL = 'https://ptgop.com/'
SCRIPT_SHA256 = 'a3cf9ba4803ee6f96e7ec2d88676072d99c5c5bad854a71195020c7d095a885f'
TARGETS = {'C1': ('Tyler Tommarello', 'Michelle Fellin'),
           'C2': ('Nick Gagianas', 'Lori McElroy'),
           'C3': ('Jim Fellen', 'Sas Argentine')}


def roll_call(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != SCRIPT_SHA256:
        raise ValueError(f'Unexpected Peters GOP script SHA-256: {digest}')
    text = path.read_text()
    pairs = {code: tuple(ast.literal_eval('[' + values + ']'))
             for code, values in re.findall(
                 r'^\s*([ABCD][123]):\s*\{ people: \[([^]]+)\]', text, re.M)}
    if len(pairs) != 12 or any(len(pair) != 2 for pair in pairs.values()):
        raise ValueError(f'Expected 12 two-person Peters precinct rows: {len(pairs)}')
    if any(pairs[code] != expected for code, expected in TARGETS.items()):
        raise ValueError('Peters C1-C3 roster names changed; inspect before updating')
    if pairs['A2'].count('Vacant') != 1:
        raise ValueError('Expected one A2 Vacant label for conflict warning')
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    roll_call(args.script)
    county = json.loads(COUNTY.read_text())
    rows = {p['name']: p for p in county['precincts']}
    if len([name for name in rows if name.startswith('PETERS ')]) != 12:
        raise ValueError('Expected 12 Peters precincts in county seat inventory')
    for code, expected in TARGETS.items():
        row = rows[f'PETERS {code[0]} {code[1]}']
        seats = row['seats']
        if len(seats) != 2:
            raise ValueError(f'Unexpected seat allocation in Peters {code}')
        if code == 'C1':
            if any(seat['status'] not in ('unknown', 'filled') for seat in seats):
                raise ValueError('Peters C1 prior seat statuses changed')
            for seat in seats:
                seat['status'] = 'filled'
        else:
            if seats[0]['status'] not in ('unknown', 'filled') or seats[1]['status'] != 'filled':
                raise ValueError(f'Peters {code} prior seat statuses changed')
            seats[0]['status'] = 'filled'
        # Roster pairs do not label the ballot's male/female positions. Existing
        # election-result holder names are retained; no new holder is assigned.
    if [seat['status'] for seat in rows['PETERS A 2']['seats']] != ['filled', 'unknown']:
        raise ValueError('Expected A2 named Committeeman and unresolved Committeewoman')
    statuses = [seat['status'] for row in county['precincts'] for seat in row['seats']]
    totals = {status: statuses.count(status) for status in
              ('filled', 'empty', 'empty_no_filer', 'unknown')}
    if totals != {'filled': 92, 'empty': 33, 'empty_no_filer': 0, 'unknown': 187}:
        raise ValueError(f'Unexpected Washington County totals: {totals}')
    checked = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    county['checked_at'] = checked
    if not any(source['url'] == SCRIPT_URL and source.get('sha256') == SCRIPT_SHA256
               for source in county['sources']):
        raise ValueError('Pinned Peters script source missing from Washington County data')
    if not any(source['url'] == PAGE_URL for source in county['sources']):
        raise ValueError('Peters roll-call page source missing from Washington County data')
    county['totals'].update(totals)
    if 'Peters Township roster check:' not in county['notes']:
        raise ValueError('Peters source-limit note missing from Washington County data')
    print(json.dumps(totals, indent=2))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=2) + '\n')


if __name__ == '__main__':
    main()
