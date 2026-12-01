#!/usr/bin/env python3
"""Build the November 2026 district directory from the published state exports.

Usage: build-pa-precinct-directory.py REGISTRATION.txt POLLING_FEATURES.json
POLLING_FEATURES.json is the concatenated ArcGIS query features ordered by
OBJECTID. Fetch all query pages with outSR=4326 and use the fields referenced
below. Keep both source inventories independent because their IDs differ.
"""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

MAP = Path(__file__).resolve().parents[1]
REGISTRATION_URL = (
    'https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/'
    'voting-and-election-statistics/voter-registration-statistics/vrstat2026_g-9098-_20261110.txt'
)
POLLING_URL = (
    'https://services3.arcgis.com/dBSpWiMm4bd648G0/arcgis/rest/services/'
    'PP_NOV_02_2026_GGSMP_FINAL/FeatureServer/0'
)
REGISTRATION_SHA = '6c0d5c5b0a056a259fe3c6785f7583f44048bba57a88f72647060ff51dd669a9'


def build(registration_path, polling_path):
    features = json.loads((MAP / 'counties.geojson').read_text())['features']
    names = sorted(feature['properties']['county'] for feature in features)
    counties = {name: {'districts': [], 'pollingSites': []} for name in names}
    proper_names = {name.upper(): name for name in names}
    if hashlib.sha256(registration_path.read_bytes()).hexdigest() != REGISTRATION_SHA:
        raise ValueError('Registration file differs from the checked November 2026 release.')

    codes = Counter()
    with registration_path.open(encoding='utf-8-sig', newline='') as file:
        for row in csv.reader(file):
            if len(row) != 39 or row[:2] != ['2026', 'G']:
                raise ValueError('Unexpected registration row format.')
            number = int(row[2])
            name = names[number - 1]
            codes[number, row[33]] += 1
            county = counties[name]
            label = ' '.join(field.strip() for field in row[26:31] if field.strip())
            county['districts'].append([row[3], label])
    for i, (name, county) in enumerate(counties.items(), 1):
        count = len(county['districts'])
        if not count or codes[i, f'{2 * i - 1:03}'] <= count / 2:
            raise ValueError(f'County code could not be verified for {name}.')
        if len({code for code, _ in county['districts']}) != count:
            raise ValueError(f'Duplicate district code in {name}.')

    sites = {name: {} for name in names}
    polling = json.loads(polling_path.read_text())
    if len(polling) != 9148 or len({p['attributes']['OBJECTID'] for p in polling}) != 9148:
        raise ValueError('Expected 9,148 distinct records from the November polling-place layer.')
    for point in polling:
        fields = point['attributes']
        county_sites = sites[proper_names[fields['CountyName'].upper()]]
        place = (fields['Description'] or '').strip()
        address = ' '.join((fields['FullAddress'] or '').split())
        x, y = point['geometry']['x'], point['geometry']['y']
        if not (-81 < x < -74 and 39 < y < 43):
            raise ValueError('Polling-point coordinates are outside the expected extent.')
        site_key = (round(x, 6), round(y, 6), place, address)
        site = county_sites.setdefault(site_key, [*site_key, []])
        site[4].append([fields['PrecinctCode'], fields['PrecinctName']])
    for name, grouped in sites.items():
        counties[name]['pollingSites'] = sorted(grouped.values(), key=lambda site: (site[2], site[3]))

    if sum(len(c['districts']) for c in counties.values()) != 9098 or len(counties) != 67:
        raise ValueError('Unexpected statewide registration coverage.')
    result = {
        'checked_at': '2026-12-01',
        'registration_source': REGISTRATION_URL,
        'polling_source': POLLING_URL,
        'counties': counties,
    }
    file = MAP / 'precincts' / 'november-2026.json'
    file.write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(Path(sys.argv[1]), Path(sys.argv[2]))
