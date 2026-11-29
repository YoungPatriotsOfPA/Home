#!/usr/bin/env python3
"""Build Yates County NY's statutory minimum committee-seat inventory.

The county election-district map and 2026 general-election sample-ballot
index were manually reconciled with the 20 labels below on 2026-11-28.
The county server returned HTTP 403 to the
download client, so no local source snapshot is claimed. If a PDF is saved
later, pass it as the sole argument to check each label with pdftotext.
This is a lower bound only; county party rules may add seats.
"""

import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'states/ny/committee/yates-county.json'
MAP_URL = 'https://www.yatescountyny.gov/DocumentCenter/View/9128/Election-District-Map'
BALLOTS_URL = 'https://www.yatescountyny.gov/318/Sample-Ballots'
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
DISTRICTS = (
    'Barrington', 'Benton 1', 'Benton 2', 'Benton 3', 'Italy',
    'Jerusalem 1', 'Jerusalem 2', 'Jerusalem 3', 'Jerusalem 4',
    'Middlesex', 'Milo 2', 'Milo 3', 'Milo 4', 'Milo 5', 'Milo 6',
    'Milo 7', 'Potter', 'Starkey 1', 'Starkey 2', 'Torrey',
)


def verify_pdf(path):
    raw = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    raw = re.sub(r'\s+', ' ', raw)
    for district in DISTRICTS:
        if district not in raw:
            raise ValueError(f'Missing election district on official map: {district}')


def build():
    if len(DISTRICTS) != 20 or len(set(DISTRICTS)) != 20:
        raise ValueError('Expected 20 unique 2026 Yates election districts')
    doc = json.loads(OUT.read_text())
    doc['checked_at'] = '2026-11-28'
    doc['as_of'] = '2026-11-28'
    doc['method'] = 'seat_allocation'
    doc['election'] = 'Statutory minimum for current election districts; committee term unverified'
    doc['seats_per_precinct'] = None
    doc['sources'] = [s for s in doc['sources'] if s['type'] != 'directory'] + [
        {'url': MAP_URL, 'title': 'Yates County election-district map: 20 town election districts, corroborated by 2026 ballot index',
         'type': 'district_allocation', 'as_of': '2026-11-28'},
        {'url': BALLOTS_URL, 'title': 'Yates County Board of Elections 2026 general-election sample-ballot index: 20 matching town election districts',
         'type': 'district_allocation', 'as_of': '2026-11-28'},
        {'url': LAW_URL, 'title': 'New York Election Law §2-104: at least two county committee members per election district',
         'type': 'rules', 'as_of': '2026-11-28'},
    ]
    doc['precincts'] = [
        {'name': label, 'seats': [
            {'seat': 'Statutory minimum member 1', 'status': 'unknown'},
            {'seat': 'Statutory minimum member 2', 'status': 'unknown'},
        ]} for label in DISTRICTS
    ]
    doc['totals'] = {'precincts': 20, 'seats': 40, 'filled': 0, 'empty': 0,
                     'empty_no_filer': 0, 'unknown': 40}
    doc['coverage'] = 'partial'
    doc['coverage_note'] = (
        'The county map and 2026 ballot index identify 20 election districts. State law requires at least two '
        'county committee members from each, establishing a 40-position minimum. County party '
        'rules may authorize additional positions; no current roster or certified committee '
        'results were found. Full capacity, occupancy, and vacancies remain unverified.'
    )
    doc['notes'] = (
        'The county map and official 2026 general-election sample-ballot index were manually reconciled with the 20 district labels on '
        'November 28, 2026. The map URL is public, but its server returned HTTP 403 to the '
        'download client, so no PDF SHA-256 is asserted. The county map also shows four county '
        'legislative districts; those are aggregates and are not committee election districts. '
        'Only the statutory minimum is counted. No absence is treated as a vacancy.'
    )
    return doc


if __name__ == '__main__':
    if len(sys.argv) > 2:
        raise SystemExit('Usage: import-yates-ny-minimum.py [official-2026-map.pdf]')
    if len(sys.argv) == 2:
        verify_pdf(Path(sys.argv[1]))
    OUT.write_text(json.dumps(build(), indent=2) + '\n')
    print('Yates NY: 20 districts, at least 40 seats, all occupancy unknown; partial')
