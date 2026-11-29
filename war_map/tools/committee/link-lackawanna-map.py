#!/usr/bin/env python3
"""Link 65 exact Lackawanna precinct labels to the 2024 map, leaving 12 opaque IDs.

The certified 2026 committee report and map both list 163 precincts. The
generic matcher links 86. This script expands the report's W-00/P-00 notation
and municipality abbreviations, accepts unique exact names only, and refuses
to assign the remaining map records labelled only "Precinct ####".
"""
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/lackawanna.json'
MAP = ROOT / 'data/lackawanna.json'
OPAQUE = {
    'Carbondale W-01 P-02', 'Carbondale W-03 P-03', 'Dunmore W-03 P-02',
    'Olyphant W-03 P-02', 'Olyphant W-04 P-01', 'Scranton W-04 P-02',
    'Scranton W-13 P-02', 'Scranton W-17 P-01',
    'South Abington Twp. W-00 P-1-2', 'South Abington Twp. W-00 P-3-2',
    'Taylor W-02 P-00', 'Taylor W-04 P-00',
}


def key(name):
    name = name.upper().replace('TOWNSHIP', '').replace('TWP.', '')
    name = name.replace('SPRINGBROOK', 'SPRING BROOK')
    return re.sub(r'[^A-Z0-9]', '', name)


def expanded(name):
    match = re.fullmatch(r'(.+) W-(\d\d) P-(.+)', name)
    if not match:
        raise ValueError(f'Unexpected 2026 precinct label: {name}')
    base, ward, precinct = match.groups()
    label = base.replace('Springbrook', 'Spring Brook')
    if ward != '00':
        label += f' W {int(ward)}'
    if precinct in ('NE', 'NW', 'SO'):
        label += ' X ' + {'NE': 'Northeast', 'NW': 'Northwest', 'SO': 'South'}[precinct]
    elif '-' in precinct:
        section, part = precinct.split('-')
        label += f' D {int(section)} X {int(part)}'
    elif precinct != '00':
        label += f' D {int(precinct)}'
    return label


def main():
    county = json.loads(COUNTY.read_text())
    map_rows = json.loads(MAP.read_text())['precincts']
    if county['county'] != 'Lackawanna' or len(county['precincts']) != 163 or len(map_rows) != 163:
        raise ValueError('Lackawanna inventories changed; review before linking')
    by_name = defaultdict(list)
    map_ids = {p['id'] for p in map_rows}
    for row in map_rows:
        by_name[key(row['name'])].append(row['id'])
    used = set()
    added = 0
    missing = set()
    for row in county['precincts']:
        if row.get('map_id'):
            if row['map_id'] not in map_ids or row['map_id'] in used:
                raise ValueError(f'Invalid or duplicate existing map ID: {row["name"]}')
            used.add(row['map_id'])
            continue
        matches = [id for id in by_name[key(expanded(row['name']))] if id not in used]
        if len(matches) == 1:
            row['map_id'] = matches[0]
            used.add(matches[0])
            added += 1
        else:
            missing.add(row['name'])
    if missing != OPAQUE or len(used) != 151 or added not in (0, 65):
        raise ValueError(f'Unexpected matches: {added} new; {len(used)} total; unmatched {sorted(missing)}')
    county['precincts'] = [
        {'name': p['name'], **({'map_id': p['map_id']} if p.get('map_id') else {}),
         **{k: v for k, v in p.items() if k not in ('name', 'map_id')}}
        for p in county['precincts']
    ]
    COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    print(f'Lackawanna map links: 151/163; {added} new; 12 opaque map IDs remain unlinked')


if __name__ == '__main__':
    main()
