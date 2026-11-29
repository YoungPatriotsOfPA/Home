#!/usr/bin/env python3
"""Build Ontario County's minimum GOP committee inventory from its GIS ED layer.

Download the county's public MapServer layer 6 query with OBJECTID, NAME,
MUNICIPALI, BOE_CODE, WARD, DISTRICT, JOINCODE and returnGeometry=false. Pass
that JSON file here. Review the county's effective-April-2026 map and the
New York committee law again when updating the pinned snapshot.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = ('https://oncorng.co.ontario.ny.us/arcgis/rest/services/'
              'OnCOR/Districts/MapServer/6/query?where=1%3D1&'
              'outFields=OBJECTID%2CNAME%2CMUNICIPALI%2CBOE_CODE%2CWARD%2CDISTRICT%2CJOINCODE&'
              'returnGeometry=false&f=json')
SOURCE_SHA = 'f58436c49ef3a96389bee53103220bd08b2fbe392082e7b2547a7cea8ce21cdf'
MAP_URL = ('https://www.ontariocountyny.gov/DocumentCenter/View/1112/'
           'Ontario-County-Election-Districts-and-Polling-Locations')
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
TARGET = ROOT / 'states/ny/committee/ontario-county.json'


def main(path):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SOURCE_SHA, 'GIS snapshot changed; review before importing'
    data = json.loads(raw)
    assert 'error' not in data and not data.get('exceededTransferLimit')
    rows = [feature['attributes'] for feature in data['features']]
    assert len(rows) == 92
    keys = [row['JOINCODE'] for row in rows]
    assert len(set(keys)) == len(keys)
    assert all(row['NAME'] and row['MUNICIPALI'] and row['JOINCODE'] for row in rows)
    precincts = [
        {'name': row['NAME'].title(), 'code': row['JOINCODE'], 'seats': [
            {'seat': 'Member 1', 'status': 'unknown'},
            {'seat': 'Member 2', 'status': 'unknown'},
        ]}
        for row in sorted(rows, key=lambda row: row['JOINCODE'])
    ]
    seats = len(precincts) * 2
    doc = {
        'county': 'Ontario County',
        'checked_at': '2026-11-28',
        'method': 'seat_allocation',
        'election': '2026 Republican county committee cycle; membership unverified',
        'as_of': '2026-04-01',
        'seats_per_precinct': 2,
        'sources': [
            {'url': LAW_URL, 'title': 'New York Election Law § 2-104: at least two county committee members per election district', 'type': 'rules', 'as_of': '2026-11-28'},
            {'url': SOURCE_URL, 'title': 'Ontario County GIS election districts, 92 distinct district codes', 'type': 'rules', 'as_of': '2026-11-28', 'sha256': SOURCE_SHA},
            {'url': MAP_URL, 'title': 'Ontario County election districts and polling locations map, effective April 1, 2026', 'type': 'rules', 'as_of': '2026-04-01'},
        ],
        'precincts': precincts,
        'totals': {'precincts': len(precincts), 'seats': seats, 'filled': 0, 'empty': 0, 'empty_no_filer': 0, 'unknown': seats},
        'coverage': 'partial',
        'coverage_note': 'The county GIS layer identifies 92 election districts, and its county map is effective April 1, 2026. State law guarantees at least two Republican county committee positions per district: 184 documented minimum. Local party rules may authorize more. All occupants and vacancies remain unverified.',
        'notes': 'GIS district codes are unique; map and GIS should be reconciled after any boundary change. This is a statutory lower bound, not a certified full party committee roster or a vacancy count.',
    }
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Ontario County:', len(precincts), 'election districts,', seats, 'minimum positions')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: import-ontario-ny-minimum.py <county-gis-query.json>'
    main(sys.argv[1])
