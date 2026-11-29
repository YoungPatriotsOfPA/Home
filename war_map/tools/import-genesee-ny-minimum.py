#!/usr/bin/env python3
"""Build Genesee County's statutory GOP committee minimum from 2026 EDs.

Save the county BOE's official June 23, 2026 primary result PDF from SOURCE_URL
and pass it here. Review a changed PDF before changing the pinned SHA-256.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = 'https://www.geneseeny.gov/files/sharedassets/county/v/1/elections/documents/primary-election-june-2026.pdf'
SOURCE_SHA = '925f85e18a9977c6e0c1c7baf9d6744233587149e04d57d8a051bd6a91e00ca8'
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
TARGET = ROOT / 'states/ny/committee/genesee-county.json'


def main(path):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SOURCE_SHA, 'Official PDF changed; review before importing'
    report = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    assert 'Genesee County Primary Election - June 23, 2026' in report
    names = []
    for line in report.replace('\f', '\n').splitlines():
        row = re.match(r'^\s*((?:City|Town) of .+?)\s+\d+(?:\s+\d+){7}\s*$', line)
        if row:
            names.append(row.group(1).strip())
    assert len(names) == 52 and len(set(names)) == 52, 'Expected 52 unique Genesee election districts'
    seats = len(names) * 2
    doc = {
        'county': 'Genesee County',
        'checked_at': '2026-11-28',
        'method': 'seat_allocation',
        'election': '2026 Republican county committee cycle; membership unverified',
        'as_of': '2026-06-23',
        'seats_per_precinct': 2,
        'sources': [
            {'url': LAW_URL, 'title': 'New York Election Law § 2-104: at least two county committee members per election district', 'type': 'rules', 'as_of': '2026-11-28'},
            {'url': SOURCE_URL, 'title': 'Genesee County Board of Elections official June 23, 2026 primary result: 52 election districts in countywide Comptroller contest', 'type': 'results', 'as_of': '2026-06-23', 'sha256': SOURCE_SHA},
        ],
        'precincts': [
            {'name': name, 'seats': [
                {'seat': 'Member 1', 'status': 'unknown'},
                {'seat': 'Member 2', 'status': 'unknown'},
            ]}
            for name in names
        ],
        'totals': {'precincts': len(names), 'seats': seats, 'filled': 0, 'empty': 0, 'empty_no_filer': 0, 'unknown': seats},
        'coverage': 'partial',
        'coverage_note': 'The county official June 2026 primary result lists 52 election districts in its countywide Comptroller contest. State law guarantees at least two Republican county committee positions per district, establishing 104 positions at minimum. County party rules may authorize more; current occupancy and vacancies are unverified.',
        'notes': 'The election result documents district geography, not Republican committee winners. This is a statutory lower bound, not a certified full party roster or vacancy count.',
    }
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Genesee County:', len(names), 'election districts,', seats, 'minimum positions')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: import-genesee-ny-minimum.py <official-primary.pdf>'
    main(sys.argv[1])
