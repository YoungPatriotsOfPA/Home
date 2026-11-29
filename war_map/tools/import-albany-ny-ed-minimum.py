#!/usr/bin/env python3
"""Verify Albany NY's dated minimum committee capacity from NYS election-district GIS.

Download the Albany rows from the state FeatureServer election-district layer
(outFields=County,Municipality,Election_District, returnGeometry=false, f=json).
The layer describes its district data as of 2025-06-12 even though it was
edited in October 2026. NY Election Law §2-104 requires at least two county
committee members per election district. This is a partial lower bound, not
a current party allocation or an occupancy roster.

Usage: python3 war_map/tools/import-albany-ny-ed-minimum.py SNAPSHOT.json [--write]
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ny/committee/albany-county.json'
SHA256 = 'b0e37cd0418cc95c5e269878266638516d99af14374c2bbd03d285aac1accc85'
GIS_URL = ('https://services6.arcgis.com/EbVsqZ18sv1kVJ3k/ArcGIS/rest/services/'
           'NYS_Elections_Districts_and_Polling_Locations/FeatureServer/4')
QUERY_URL = (GIS_URL + '/query?where=County%3D%27Albany%27&outFields='
             'County%2CMunicipality%2CElection_District&returnGeometry=false&f=json')
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    raw = args.snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError('NYS Albany GIS snapshot checksum changed; review its vintage and districts')
    data = json.loads(raw)
    if data.get('exceededTransferLimit') or 'error' in data:
        raise ValueError('NYS GIS query incomplete or failed')
    features = data['features']
    if len(features) != 234:
        raise ValueError(f'Expected 234 Albany GIS election districts, got {len(features)}')
    labels = []
    for feature in features:
        attr = feature['attributes']
        if set(attr) != {'County', 'Municipality', 'Election_District'} or attr['County'] != 'Albany':
            raise ValueError(f'Unexpected GIS attributes: {attr}')
        label = attr['Election_District']
        if not label or not attr['Municipality']:
            raise ValueError(f'GIS district without a name: {attr}')
        labels.append(label)
    if len(set(labels)) != 234:
        raise ValueError('GIS district labels are not unique')
    rows = [{'name': label, 'seats': [
        {'seat': 'Member 1', 'status': 'unknown'},
        {'seat': 'Member 2', 'status': 'unknown'},
    ]} for label in sorted(labels)]
    county = json.loads(COUNTY.read_text())
    if county['county'] != 'Albany County' or any(
        s['status'] != 'unknown' for p in county['precincts'] for s in p['seats']
    ):
        raise ValueError('Existing verified Albany seats need reconciliation before a rebuild')
    if not args.write:
        if county['precincts'] != rows:
            raise ValueError('Albany file differs from the dated 234-district GIS snapshot')
        print('Albany: 234 dated GIS election districts; at least 468 seats, all occupancy unknown')
        return
    county.update({
        'checked_at': '2026-11-28',
        'method': 'seat_allocation',
        'election': 'Republican county committee cycle; most recent certified winners unverified',
        'as_of': '2025-06-12',
        'seats_per_precinct': 2,
        'precincts': rows,
        'totals': {'precincts': 234, 'seats': 468, 'filled': 0, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': 468},
        'coverage': 'partial',
        'coverage_note': ('Dated GIS minimum: 234 election districts as of June 2025 and at least '
                          'two GOP committee seats each. Additional seats, later district changes, '
                          'election outcomes and current membership are unverified.'),
        'notes': ('NYS election-district GIS identifies 234 unique Albany County districts. Its '
                  'layer description dates district data to June 12, 2025; an October 2026 edit '
                  'does not by itself establish a newer district vintage. New York Election Law '
                  '§2-104 provides at least two county committee members per election district, '
                  'so these 468 positions are a lower bound, not a complete 2026 party allocation. '
                  'The county may authorize additional members or have changed district boundaries. '
                  'The county petition documents were unavailable by direct download at this check; '
                  'no certified committee winners or current precinct roster was verified. All '
                  'occupancy remains unknown; this partial record is excluded from state totals.'),
    })
    county['sources'] = [
        {'url': LAW_URL, 'title': 'New York Election Law §2-104: at least two county committee members per election district',
         'type': 'rules', 'as_of': '2026-11-28'},
        {'url': GIS_URL, 'title': 'NYS election-district GIS layer; description dates districts to June 12, 2025',
         'type': 'source_directory', 'as_of': '2025-06-12'},
        {'url': QUERY_URL, 'title': 'NYS GIS Albany County election-district attribute snapshot: 234 unique district labels',
         'type': 'seat_allocation', 'as_of': '2025-06-12', 'sha256': SHA256},
        {'url': 'https://albanycountyny.gov/departments/board-of-elections/petitions',
         'title': 'Albany County Board of Elections petition directory; current winners not established',
         'type': 'source_directory', 'as_of': '2026-11-28'},
    ]
    COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    print('Wrote Albany: 234 dated GIS election districts; at least 468 seats, all occupancy unknown')


if __name__ == '__main__':
    main()
