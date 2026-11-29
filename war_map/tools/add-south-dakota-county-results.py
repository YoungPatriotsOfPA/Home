#!/usr/bin/env python3
"""Restore 2024 countywide results for South Dakota areas without precinct data.

Usage:
  python3 -I war_map/tools/add-south-dakota-county-results.py CANVASS.pdf CENSUS.zip [--check]

The inputs are the official 2024 state canvass and Census 2024 county
cartographic-boundary shapefile listed in the South Dakota index. The ten
added areas are county totals, never inferred precinct totals. Review a new
source edition before changing either pinned digest.
"""

import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import zipfile
from importlib.machinery import SourceFileLoader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILDER = SourceFileLoader('build_states_sd', os.path.join(ROOT, 'tools', 'build-states.py')).load_module()
STATE = os.path.join(ROOT, 'states', 'sd')
CANVASS_SHA256 = 'a9be018609c45e97c5b9b9c41d7f53dffc9c3390746486c115739e6d6d072c9c'
CENSUS_SHA256 = 'da4051717caec55c75e3748c3608c2a3dbde8d1ff401bbaf4f952e3c3fb63ef1'
CANVASS_URL = ('https://sdsos.gov/elections-voting/assets/Archive/2024%20Assets/'
               'Recount-Canvass-and-Canvass-Docs-General/2024GeneralElectionCanvassWithCert.pdf')
CENSUS_URL = 'https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip'
CHECKED_AT = '2026-11-28'
MISSING = {
    '46011': 'Brookings', '46013': 'Brown', '46043': 'Douglas',
    '46055': 'Haakon', '46065': 'Hughes', '46069': 'Hyde',
    '46081': 'Lawrence', '46107': 'Potter', '46119': 'Sully',
    '46135': 'Yankton',
}


def verified_file(path, digest):
    raw = open(path, 'rb').read()
    assert hashlib.sha256(raw).hexdigest() == digest, f'{path}: source edition changed'
    return raw


def results(path):
    # Certificate is PDF page 1; presidential county table is pages 2–3.
    plain = subprocess.check_output(['pdftotext', '-f', '2', '-l', '3', '-layout', path, '-'])
    lines = plain.decode('utf-8').splitlines()
    row = re.compile(r'^\s*([A-Za-z]+(?:\s+[A-Za-z]+)?)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s*$')
    observed = {}
    for line in lines:
        m = row.match(line)
        if m:
            observed[m[1]] = tuple(int(v.replace(',', '')) for v in m.groups()[1:])
    assert observed['Total'] == (146859, 2778, 272081, 7204)
    assert len(observed) == 67, f'{len(observed) - 1} county rows expected 66'
    return observed


def boundaries(raw):
    with zipfile.ZipFile(__import__('io').BytesIO(raw)) as archive:
        base = 'cb_2024_us_county_500k'
        dbf = archive.read(base + '.dbf')
        shp = archive.read(base + '.shp')
    count = struct.unpack_from('<I', dbf, 4)[0]
    header = struct.unpack_from('<H', dbf, 8)[0]
    record_length = struct.unpack_from('<H', dbf, 10)[0]
    fields = []
    for pos in range(32, header - 1, 32):
        if dbf[pos] == 13:
            break
        fields.append((dbf[pos:pos + 11].split(b'\0')[0].decode(), dbf[pos + 16]))
    assert {'GEOID', 'NAME'} <= {name for name, _ in fields}
    found = {}
    cursor = 100
    for i in range(count):
        _, length = struct.unpack_from('>II', shp, cursor)
        shape = cursor + 8
        row = dbf[header + i * record_length:header + (i + 1) * record_length]
        attrs, col = {}, 1
        for name, width in fields:
            attrs[name] = row[col:col + width].decode('latin-1').strip()
            col += width
        fips = attrs['GEOID']
        if fips in MISSING:
            assert attrs['NAME'] == MISSING[fips]
            assert struct.unpack_from('<I', shp, shape)[0] == 5  # Polygon
            parts, points = struct.unpack_from('<II', shp, shape + 36)
            assert parts == 1, f'{fips}: county geometry needs multipart handling'
            start = struct.unpack_from('<I', shp, shape + 44)[0]
            assert start == 0
            coordinates = [list(struct.unpack_from('<dd', shp, shape + 48 + 16 * j)) for j in range(points)]
            assert coordinates[0] == coordinates[-1]
            found[fips] = BUILDER.geom({'type': 'Polygon', 'coordinates': [coordinates]})
        cursor += 8 + 2 * length
    assert set(found) == set(MISSING)
    return found


def main(pdf, county_zip, check):
    verified_file(pdf, CANVASS_SHA256)
    values = results(pdf)
    shapes = boundaries(verified_file(county_zip, CENSUS_SHA256))
    index_path = os.path.join(STATE, 'index.json')
    index = json.load(open(index_path))
    assert index['state'] == 'SD' and index['counties_total'] == 66
    by_fips = {c['fips']: c for c in index['counties']}
    assert set(by_fips) & set(MISSING) in (set(), set(MISSING))
    # Every originally mapped county must also match the certified canvass.
    # This catches a changed base map even if the statewide sums happen to agree.
    for county in index['counties']:
        if county.get('unit_type') == 'county':
            continue
        dem, libertarian, rep, independent = values[county['name'].removesuffix(' County')]
        assert (county['dem'], county['rep'], county['total']) == (
            dem, rep, dem + libertarian + rep + independent), county['name']
    for fips, name in MISSING.items():
        dem, libertarian, rep, independent = values[name]
        total = dem + libertarian + rep + independent
        geometry = shapes[fips]
        county = {
            'fips': fips, 'name': name + ' County', 'slug': BUILDER.slug(name + ' County'),
            'bbox': BUILDER.bbox([geometry]), 'units': 1,
            'unit_type': 'county', 'rep': rep, 'dem': dem, 'total': total,
            'source_url': CANVASS_URL, 'source_checked_at': CHECKED_AT,
            'boundary_source_url': CENSUS_URL, 'boundary_year': 2024,
        }
        if fips in by_fips:
            assert by_fips[fips] == county, f'{name}: existing county differs'
        else:
            by_fips[fips] = county
            for key in ('rep', 'dem', 'total'):
                index['totals'][key] += county[key]
            index['totals']['units'] += 1
        feature = {
            'type': 'Feature', 'geometry': geometry,
            'properties': {
                'id': fips, 'name': name + ' County', 'unit_type': 'county',
                'unit_label': 'County result', 'rep': rep, 'dem': dem, 'total': total,
                'official': True, 'boundary_note': '2024 Census county boundary; certified countywide vote total',
                'result_note': 'Countywide vote total; precinct-level geography is not shown',
                'source_url': CANVASS_URL, 'source_checked_at': CHECKED_AT,
            },
        }
        path = os.path.join(STATE, county['slug'] + '.json')
        data = {'type': 'FeatureCollection', 'county': county['name'], 'features': [feature]}
        if check:
            assert json.load(open(path)) == data, f'{name}: county file changed'
        else:
            with open(path, 'w') as out:
                json.dump(data, out, separators=(',', ':'))
    index['counties'] = [by_fips[k] for k in sorted(by_fips)]
    index['missing_counties'] = []
    index['coverage_note'] = ('Ten counties use certified countywide results because their precinct-level '
                              'geography is not reliably matched to the result units; the other 56 counties '
                              'retain the original mapped precinct results.')
    index['countywide_counties'] = 10
    index['checked_at'] = CHECKED_AT
    assert len(index['counties']) == 66 and index['totals'] == {
        'rep': 272081, 'dem': 146859, 'total': 428922, 'units': 636,
    }
    if check:
        assert json.load(open(index_path)) == index, 'state index changed'
    else:
        with open(index_path, 'w') as out:
            json.dump(index, out, indent=1)
            out.write('\n')
    print('South Dakota: 66/66 counties; 56 precinct-mapped, 10 countywide; certified statewide vote totals match')


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4) or (len(sys.argv) == 4 and sys.argv[3] != '--check'):
        raise SystemExit('Usage: add-south-dakota-county-results.py CANVASS.pdf CENSUS.zip [--check]')
    main(sys.argv[1], sys.argv[2], len(sys.argv) == 4)
