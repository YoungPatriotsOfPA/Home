#!/usr/bin/env python3
"""Check every state map index against its county GeoJSON files.

Run after rebuilding election maps or applying a sourced county overlay:
  python3 -I war_map/tools/verify-state-map-index.py [ST]

This checks internal consistency, not whether a source's votes or boundaries
are correct. Source-specific importers perform those checks.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'states'


def check(path):
    index = json.loads(path.read_text())
    state = index['state']
    if index.get('unavailable'):
        return 0
    counties = index['counties']
    assert len(counties) + len(index['missing_counties']) == index['counties_total'], state
    assert len({c['fips'] for c in counties}) == len(counties), state
    assert not {c['fips'] for c in counties} & {c['fips'] for c in index['missing_counties']}, state
    totals = {key: 0 for key in ('rep', 'dem', 'total', 'units')}
    units = 0
    for county in counties:
        filename = path.parent / (county['slug'] + '.json')
        data = json.loads(filename.read_text())
        features = data['features']
        assert len(features) == county['units'], f'{state}: {county["name"]} unit count'
        assert all(f.get('geometry') and f.get('properties') for f in features), filename
        for key in totals:
            totals[key] += county[key]
            if key != 'units':
                actual = sum(f['properties'][key] for f in features)
                assert actual == county[key], f'{state}: {county["name"]} {key}: {actual} != {county[key]}'
        if county.get('unit_type') == 'county':
            assert len(features) == 1, filename
            props = features[0]['properties']
            assert props.get('unit_type') == 'county' and props.get('unit_label') == 'County result', filename
            assert props.get('result_note') and props.get('source_url') and props.get('source_checked_at'), filename
        units += len(features)
    assert totals == index['totals'], f'{state}: index totals {index["totals"]} != {totals}'
    return units


def main(argv):
    if len(argv) > 1 or (argv and (len(argv[0]) != 2 or not argv[0].isalpha())):
        raise SystemExit('Usage: verify-state-map-index.py [ST]')
    paths = [ROOT / argv[0].lower() / 'index.json'] if argv else sorted(ROOT.glob('*/index.json'))
    count = sum(check(path) for path in paths)
    print(f'Checked {len(paths)} state indexes and {count} mapped result units')


if __name__ == '__main__':
    main(sys.argv[1:])
