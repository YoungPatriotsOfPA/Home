#!/usr/bin/env python3
"""Add Issaquena's certified 2024 precinct votes to a built Mississippi map.

Download the Mississippi MARIS 2020 voting-district GeoJSON query documented in
war_map/states/README.md, then run:
  python3 -I war_map/tools/add-issaquena-ms.py /path/to/issaquena-2020-vtd.geojson

The 2020 boundaries are a dated display proxy, not verified 2024 boundaries.
"""
import hashlib
import json
import os
import sys

from importlib.machinery import SourceFileLoader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILDER = SourceFileLoader('build_states', os.path.join(ROOT, 'tools', 'build-states.py')).load_module()
GEO_SHA256 = '85e22ba0a6c82bedefb4f28f052cdd217dd6b4bae3501d65084bc25eee29fefd'
RESULT_URL = 'https://www.sos.ms.gov/elections/electionresults/2024General/County%20Results/Issaquena.pdf'
NUMBER_URL = ('https://content.govdelivery.com/attachments/MSSOS/2024/11/04/file_attachments/'
              '3057045/11-4-2024%20BP-35.pdf')
GEOMETRY_URL = ('https://gis.mississippi.edu/server/rest/services/Political/'
                'MS_VotingPrecincts_2020/MapServer/0/query?where=COUNTYFP20%3D%27055%27'
                '&outFields=GEOID20%2CNAME20&outSR=4326&f=geojson')
CHECKED_AT = '2026-11-28'

# The certified county recapitulation lists the candidate totals by named precinct.
# "total" includes every presidential candidate on the report, not just Trump/Harris.
VOTES = {
    1: ('Valley Park Community Center', 82, 41, 130),
    2: ('Tallula Community Center', 58, 75, 140),
    3: ('Mayersville Courthouse', 12, 105, 126),
    4: ('Addie Voting Precinct', 83, 13, 103),
    5: ('Grace Voting Precinct', 61, 53, 123),
}


def main(path):
    raw = open(path, 'rb').read()
    assert hashlib.sha256(raw).hexdigest() == GEO_SHA256, 'Geometry changed; review it before rebuilding'
    source = json.loads(raw)
    assert len(source['features']) == 5
    features = []
    for src in source['features']:
        prop = src['properties']
        number = int(prop['NAME20'].removeprefix('District '))
        assert prop['GEOID20'] == f'280550001{number:02d}'
        name, rep, dem, total = VOTES[number]
        geometry = BUILDER.geom(src['geometry'])
        assert geometry and total >= rep + dem
        features.append({'type': 'Feature', 'geometry': geometry, 'properties': {
            'id': f'28055-{number}-{name}', 'name': name, 'rep': rep, 'dem': dem,
            'total': total, 'official': False,
            'boundary_note': '2020 Census voting-district boundary; 2024 boundary not independently confirmed',
            'source_url': RESULT_URL, 'source_checked_at': CHECKED_AT,
        }})
    features.sort(key=lambda f: f['properties']['name'])
    assert {f['properties']['name'] for f in features} == {v[0] for v in VOTES.values()}
    sums = {k: sum(f['properties'][k] for f in features) for k in ('rep', 'dem', 'total')}
    assert sums == {'rep': 296, 'dem': 287, 'total': 622}

    state = os.path.join(ROOT, 'states', 'ms')
    index_path = os.path.join(state, 'index.json')
    index = json.load(open(index_path))
    assert index['state'] == 'MS'
    existing = next((c for c in index['counties'] if c['fips'] == '28055'), None)
    if existing:
        for k, v in {'units': 5, **sums}.items():
            assert existing[k] == v, f'Existing Issaquena {k} differs; inspect before overwrite'
    else:
        county = {'fips': '28055', 'name': 'Issaquena County', 'slug': 'issaquena-county',
                  'bbox': BUILDER.bbox([f['geometry'] for f in features]), 'units': 5,
                  **sums, 'source_url': RESULT_URL, 'source_checked_at': CHECKED_AT,
                  'precinct_number_source_url': NUMBER_URL,
                  'boundary_source_url': GEOMETRY_URL, 'boundary_year': 2020}
        index['counties'].append(county)
        index['counties'].sort(key=lambda c: c['fips'])
        for k, v in sums.items(): index['totals'][k] += v
        index['totals']['units'] += 5
        index['missing_counties'] = [c for c in index['missing_counties'] if c['fips'] != '28055']
        index['coverage_note'] = None if not index['missing_counties'] else (
            f'The source has no usable mapped precinct results for {len(index["missing_counties"])} '
            f'of {index["counties_total"]} county areas. State vote totals shown here sum mapped units only.')
        index['checked_at'] = CHECKED_AT
    assert len(index['counties']) == index['counties_total'] == 82
    assert len(index['missing_counties']) == 0

    with open(os.path.join(state, 'issaquena-county.json'), 'w') as out:
        json.dump({'type': 'FeatureCollection', 'county': 'Issaquena County',
                   'features': features}, out, separators=(',', ':'))
    with open(index_path, 'w') as out:
        json.dump(index, out, indent=1)
        out.write('\n')
    print('Issaquena: 5 precincts, Trump 296, Harris 287, total 622; Mississippi counties 82/82')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: add-issaquena-ms.py ISSAQUENA-2020-VTD.geojson')
    main(sys.argv[1])
