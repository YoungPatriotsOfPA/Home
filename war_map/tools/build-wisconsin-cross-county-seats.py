#!/usr/bin/env python3
"""Record Wisconsin statutory party seats whose member's county is unknown.

Download the official 2026 DOA minor-civil-division workbook and January/July
LTSB ward snapshots (same inputs as build-wisconsin-statutory-districts.py):

  python3 -I war_map/tools/build-wisconsin-cross-county-seats.py \
    --mcd Final_Ests_MCD_2026.xlsx --january january.json --july july.json

Add --write to update WI's state-level cross-county section. Only municipalities
with 2020 population at most 7,500, positive population in every listed county,
and a matching entry in both ward snapshots qualify. Each has one statutory
seat, but § 8.17(5)(a) places its member on the county committee of residence.
No county assignment or occupant is inferred.
"""

import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'states/wi/committee.json'
COUNTY_DIR = ROOT / 'states/wi/committee'
SOURCE_SCRIPT = Path(__file__).with_name('build-wisconsin-statutory-districts.py')
SPEC = importlib.util.spec_from_file_location('wisconsin_districts', SOURCE_SCRIPT)
WI = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WI)
RULE_URL = 'https://docs.legis.wisconsin.gov/statutes/statutes/8/17'
POPULATION_URL = 'https://docs.legis.wisconsin.gov/statutes/statutes/990/01/29'
CHECKED = '2026-11-28'


def build(mcd, january, july):
    if hashlib.sha256(mcd.read_bytes()).hexdigest() != WI.MCD_SHA:
        raise ValueError('2026 DOA workbook changed; review before updating')
    WI.check_ward_snapshot(january, WI.JAN_SHA, WI.JAN_CONTENT_SHA, 'January')
    WI.check_ward_snapshot(july, WI.JUL_SHA, WI.JUL_CONTENT_SHA, 'July')
    jan, jul = WI.ward_sets(january), WI.ward_sets(july)
    groups = defaultdict(list)
    for row in WI.spreadsheet_rows(mcd):
        if row.get('C') == '*':
            kind, name = row['B'][0], WI.mcd_name(row['B'][2:])
            groups[(kind, WI.mcd_key(name))].append((name, row['D'], int(row['F'])))
    county_seats = set()
    for path in COUNTY_DIR.glob('*.json'):
        data = json.loads(path.read_text())
        county_seats.update(p['name'] for p in data['precincts'])
    districts = []
    for (kind, _), parts in sorted(groups.items(), key=lambda item: item[0]):
        if len(parts) < 2 or any(population <= 0 for _, _, population in parts):
            continue
        population = sum(pop for _, _, pop in parts)
        if population > 7500:
            continue
        names = {name for name, _, _ in parts}
        if len(names) != 1:
            raise ValueError(f'Inconsistent municipality labels: {names}')
        name = names.pop()
        municipality = (kind, WI.mcd_key(name))
        counties = sorted(county for _, county, _ in parts)
        if len(set(counties)) != len(counties):
            raise ValueError(f'Duplicate county for {name}')
        for county in counties:
            if municipality not in jan[WI.county_key(county)] or municipality not in jul[WI.county_key(county)]:
                raise ValueError(f'{name} missing from {county} ward snapshot')
        label = f'{WI.LABEL[kind]} of {name}'
        if label in county_seats:
            raise ValueError(f'{label} already appears in a county inventory')
        districts.append({
            'name': f'{label} statutory election district',
            'counties': [f'{county} County' for county in counties],
            'population_2020': population,
            'seats': [{'seat': 'Election-district committeeman or committeewoman',
                       'status': 'unknown'}],
        })
    if len(districts) != 33 or len({d['name'] for d in districts}) != 33:
        raise ValueError(f'Expected 33 distinct cross-county small-municipality seats; found {len(districts)}')
    return {
        'checked_at': CHECKED,
        'coverage': 'partial',
        'election': '2026 Wisconsin county party committee cycle; membership unverified',
        'as_of': '2026-07-01',
        'sources': [
            {'url': RULE_URL, 'title': 'Wisconsin Statutes § 8.17(1)(b), (5)(a): one party representative per statutory election district; county committee membership by residence', 'type': 'rules', 'as_of': CHECKED},
            {'url': POPULATION_URL, 'title': 'Wisconsin Statutes § 990.01(29): population means latest federal census', 'type': 'rules', 'as_of': CHECKED},
            {'url': WI.MCD_URL, 'title': 'Wisconsin Department of Administration 2026 minor civil divisions: 2020 Census population and county-crossing municipality flags', 'type': 'district_allocation', 'as_of': CHECKED, 'sha256': WI.MCD_SHA},
            {'url': WI.JAN_URL, 'title': 'Wisconsin LTSB January 2026 county-clerk municipal ward snapshot', 'type': 'district_allocation', 'as_of': CHECKED, 'sha256': WI.JAN_SHA},
            {'url': WI.JUL_URL, 'title': 'Wisconsin LTSB July 2026 county-clerk municipal ward snapshot', 'type': 'district_allocation', 'as_of': CHECKED, 'sha256': WI.JUL_SHA},
        ],
        'districts': districts,
        'totals': {'districts': 33, 'seats': 33, 'filled': 0,
                   'empty': 0, 'empty_no_filer': 0, 'unknown': 33},
        'notes': ('These 33 small cities and villages span county lines. Each has one statewide statutory party district seat under § 8.17(1)(b), but its current occupant and the county of residence under § 8.17(5)(a) are unverified. They are displayed separately and excluded from every county and statewide complete-county total. Other cross-county municipalities, including those above 7,500 people or with a zero-population county fragment in the 2020 Census workbook, remain unresolved.'),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mcd', type=Path, required=True)
    parser.add_argument('--january', type=Path, required=True)
    parser.add_argument('--july', type=Path, required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    proposed = build(args.mcd, args.january, args.july)
    data = json.loads(STATE.read_text())
    if data.get('cross_county') and data['cross_county'] != proposed:
        raise ValueError('Existing WI cross-county records differ; review before updating')
    if args.write:
        data['cross_county'] = proposed
        STATE.write_text(json.dumps(data, indent=1))
    print(json.dumps({'districts': len(proposed['districts']),
                      'seats': proposed['totals']['seats'],
                      'unknown': proposed['totals']['unknown'],
                      'assigned_to_county': 0, 'written': args.write}))


if __name__ == '__main__':
    main()
