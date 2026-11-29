#!/usr/bin/env python3
"""Overlay Oklahoma and Tulsa's certified 2024 precinct votes on the OK map.

After rebuilding the New York Times base map, save the official Oklahoma
Certification Report and the OU CSA/INCog precinct GeoJSON, then run:

  python3 -I war_map/tools/add-oklahoma-missing-counties.py REPORT.pdf PRECINCTS.geojson

The input digests, exact 541 precinct-code join, and vote sums are pinned below.
The GIS metadata says its boundaries were last updated in 2024; their precise
election-day version is not independently certified by the report.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from importlib.machinery import SourceFileLoader


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILDER = SourceFileLoader('build_states_ok', os.path.join(ROOT, 'tools', 'build-states.py')).load_module()
PDF_SHA256 = 'ee17f522e34be6fa4856c32c89227acf404230ccdf3662b0cfa7b1e3662c5164'
GEO_SHA256 = 'b19507a8a6355cce37ff30dcd0ea42f13579ae61f5858c7a10a1ea4a6d1a2680'
RESULT_URL = 'https://oklahoma.gov/content/dam/ok/en/elections/files/ecr2026/2024_ecr.pdf'
GEOMETRY_URL = ('https://map11.incog.org/arcgis11wa/rest/services/PCT_OK_State/'
                'FeatureServer/0/query?where=COUNTY%20IN%20(%2755%27,%2772%27)'
                '&outFields=PCT_CEB,COUNTY,COUNTY_NAM,GeoID,DIST_NAME,Precinct'
                '&outSR=4326&f=geojson')
CHECKED_AT = '2026-11-28'
COUNTIES = {
    '55': ('40109', 'Oklahoma County', 'oklahoma-county', 290, (114036, 103684, 223330)),
    '72': ('40143', 'Tulsa County', 'tulsa-county', 251, (124300, 83522, 212834)),
}
ROW = re.compile(r'^\s*(OKLAHOMA|TULSA) COUNTY PCT (\d{6})\s+'
                 r'([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s*$', re.M)
BOUNDARY_NOTE = ('University of Oklahoma CSA precinct boundary based on county election boards; '
                 'GIS metadata says updated in 2024, but election-day geometry was not independently certified')


def pinned(path, digest):
    raw = open(path, 'rb').read()
    actual = hashlib.sha256(raw).hexdigest()
    assert actual == digest, f'{path}: source changed ({actual}); review before rebuilding'
    return raw


def certified_rows(path):
    pinned(path, PDF_SHA256)
    text = subprocess.check_output(['pdftotext', '-layout', path, '-'], text=True)
    rows = {}
    for match in ROW.finditer(text):
        county_name, code, *values = match.groups()
        values = [int(n.replace(',', '')) for n in values]
        assert code.startswith('55' if county_name == 'OKLAHOMA' else '72')
        assert code not in rows, f'duplicate certified precinct {code}'
        oliver, trump, harris, kennedy, garrity = values
        rows[code] = (trump, harris, sum(values))
    assert len(rows) == 541, f'expected 541 certified rows, found {len(rows)}'
    for county, (_, _, _, count, sums) in COUNTIES.items():
        subset = [v for k, v in rows.items() if k.startswith(county)]
        assert len(subset) == count
        assert tuple(sum(v[i] for v in subset) for i in range(3)) == sums
    return rows


def geometry_features(path, rows):
    raw = pinned(path, GEO_SHA256)
    source = json.loads(raw)
    assert source['type'] == 'FeatureCollection'
    assert len(source['features']) == 541
    by_county = {'55': [], '72': []}
    codes = set()
    for src in source['features']:
        props = src['properties']
        county = props['COUNTY']
        assert county in COUNTIES
        code = props['PCT_CEB']
        assert code.startswith(county) and len(code) == 6 and code not in codes
        assert props['COUNTY_NAM'] == COUNTIES[county][1].removesuffix(' County').upper()
        assert code in rows, f'GIS precinct lacks certified result: {code}'
        codes.add(code)
        geom = BUILDER.geom(src['geometry'])
        assert geom, f'no polygon for {code}'
        rep, dem, total = rows[code]
        by_county[county].append({'type': 'Feature', 'geometry': geom, 'properties': {
            'id': code, 'name': f'Precinct {code}', 'rep': rep, 'dem': dem,
            'total': total, 'official': False, 'boundary_note': BOUNDARY_NOTE,
            'source_url': RESULT_URL, 'source_checked_at': CHECKED_AT,
        }})
    assert codes == set(rows), f'precinct join mismatch: {len(codes)} GIS, {len(rows)} results'
    for county, features in by_county.items():
        features.sort(key=lambda f: f['properties']['id'])
        assert len(features) == COUNTIES[county][3]
    return by_county


def main(pdf_path, geojson_path):
    rows = certified_rows(pdf_path)
    by_county = geometry_features(geojson_path, rows)
    state = os.path.join(ROOT, 'states', 'ok')
    index_path = os.path.join(state, 'index.json')
    index = json.load(open(index_path))
    assert index['state'] == 'OK' and index['counties_total'] == 77
    for county, features in by_county.items():
        fips, name, slug, count, (rep, dem, total) = COUNTIES[county]
        filename = os.path.join(state, slug + '.json')
        with open(filename, 'w') as target:
            json.dump({'type': 'FeatureCollection', 'county': name, 'features': features},
                      target, separators=(',', ':'))
        existing = next((c for c in index['counties'] if c['fips'] == fips), None)
        if existing:
            assert (existing['units'], existing['rep'], existing['dem'], existing['total']) == (count, rep, dem, total)
            continue
        index['counties'].append({
            'fips': fips, 'name': name, 'slug': slug,
            'bbox': BUILDER.bbox([f['geometry'] for f in features]),
            'units': count, 'rep': rep, 'dem': dem, 'total': total,
            'source_url': RESULT_URL, 'source_checked_at': CHECKED_AT,
            'boundary_source_url': GEOMETRY_URL,
            'boundary_note': BOUNDARY_NOTE,
        })
        index['totals']['rep'] += rep
        index['totals']['dem'] += dem
        index['totals']['total'] += total
        index['totals']['units'] += count
    index['counties'].sort(key=lambda c: c['fips'])
    index['missing_counties'] = [c for c in index['missing_counties']
                                 if c['fips'] not in ('40109', '40143')]
    assert len(index['counties']) == index['counties_total'] == 77
    assert not index['missing_counties']
    index['coverage_note'] = None
    index['checked_at'] = CHECKED_AT
    with open(index_path, 'w') as target:
        json.dump(index, target, indent=1)
        target.write('\n')
    print('Oklahoma 290 precincts; Tulsa 251 precincts; Oklahoma counties 77/77')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: add-oklahoma-missing-counties.py CERTIFIED_REPORT.pdf PRECINCTS.geojson')
    main(*sys.argv[1:])
