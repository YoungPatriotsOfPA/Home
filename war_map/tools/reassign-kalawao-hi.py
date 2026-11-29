#!/usr/bin/env python3
"""Assign Hawaii precinct 13-09 to Kalawao using the 2024 state GIS boundary.

After rebuilding the base HI files, download the GeoJSON query in GEOMETRY_URL
and run `python3 -I war_map/tools/reassign-kalawao-hi.py FILE.geojson`.
The hash pins the reviewed GIS response; review new editions before updating it.
"""
import hashlib
import json
import os
import sys
from importlib.machinery import SourceFileLoader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILDER = SourceFileLoader('build_states', os.path.join(ROOT, 'tools', 'build-states.py')).load_module()
GEOMETRY_SHA256 = '406e12ffd2531790358f04d15b5bcf97d295f9989c0efa6c76fa4ee5f253f6dd'
GEOMETRY_URL = ('https://geodata.hawaii.gov/arcgis/rest/services/AdminBnd/MapServer/13/query?'
                'where=dp%3D%2713-09%27&outFields=*&outSR=4326&f=geojson')
RESULT_URL = 'https://files.hawaii.gov/elections/files/results/2024/General/precinct.pdf'
MAP_URL = 'https://files.hawaii.gov/elections/files/maps/Election2024Maps/HD_13.pdf'
CHECKED_AT = '2026-11-28'
VOTES = {'rep': 3, 'dem': 15, 'total': 18}


def write(path, data, *, compact=False):
    with open(path, 'w') as out:
        json.dump(data, out, separators=(',', ':') if compact else None,
                  indent=None if compact else 1)
        if not compact:
            out.write('\n')


def main(path):
    raw = open(path, 'rb').read()
    assert hashlib.sha256(raw).hexdigest() == GEOMETRY_SHA256, 'Review changed GIS geometry'
    source = json.loads(raw)
    assert len(source['features']) == 1
    original = source['features'][0]
    assert original['properties']['dp'] == '13-09'
    geometry = BUILDER.geom(original['geometry'])
    assert geometry
    bounds = BUILDER.bbox([geometry])
    assert -157.1 < bounds[0] < -156.9 and 21.1 < bounds[1] < 21.2
    state = os.path.join(ROOT, 'states', 'hi')
    maui_path = os.path.join(state, 'maui-county.json')
    index_path = os.path.join(state, 'index.json')
    maui = json.load(open(maui_path))
    index = json.load(open(index_path))
    assert index['state'] == 'HI' and index['counties_total'] == 5
    matches = [f for f in maui['features'] if f['properties']['name'] == '13-09']
    if matches:
        assert len(matches) == 1
        assert all(matches[0]['properties'][k] == v for k, v in VOTES.items())
        maui['features'] = [f for f in maui['features'] if f is not matches[0]]
        county = next(c for c in index['counties'] if c['fips'] == '15009')
        assert county['units'] == len(maui['features']) + 1
        county['units'] -= 1
        for key, value in VOTES.items():
            county[key] -= value
        # A fresh base build may have included Kalawao in Maui's bounding box.
        county['bbox'] = BUILDER.bbox([f['geometry'] for f in maui['features']])
    else:
        assert os.path.isfile(os.path.join(state, 'kalawao-county.json'))
    feature = {'type': 'Feature', 'geometry': geometry, 'properties': {
        'id': '15005-13-09', 'name': '13-09', **VOTES, 'official': True,
        'source_url': RESULT_URL, 'source_checked_at': CHECKED_AT,
        'boundary_source_url': GEOMETRY_URL,
        'boundary_note': '2024 Hawaii Office of Elections precinct boundary'}}
    kalawao = {'type': 'FeatureCollection', 'county': 'Kalawao County', 'features': [feature]}
    existing = next((c for c in index['counties'] if c['fips'] == '15005'), None)
    if existing:
        assert all(existing[k] == v for k, v in {**VOTES, 'units': 1}.items())
    else:
        index['counties'].append({'fips': '15005', 'name': 'Kalawao County',
                                  'slug': 'kalawao-county', 'bbox': bounds,
                                  'units': 1, **VOTES, 'source_url': RESULT_URL,
                                  'source_checked_at': CHECKED_AT,
                                  'county_source_url': MAP_URL,
                                  'boundary_source_url': GEOMETRY_URL})
        index['counties'].sort(key=lambda c: c['fips'])
    index['missing_counties'] = [c for c in index['missing_counties'] if c['fips'] != '15005']
    assert len(index['counties']) == 5 and not index['missing_counties']
    index['coverage_note'] = None
    index['checked_at'] = CHECKED_AT
    write(maui_path, maui, compact=True)
    write(os.path.join(state, 'kalawao-county.json'), kalawao, compact=True)
    write(index_path, index)
    print('HI: Kalawao 13-09 is separate; Harris 15, Trump 3; 5/5 counties mapped')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: reassign-kalawao-hi.py KALAWAO-2024-PRECINCT.geojson')
    main(sys.argv[1])
