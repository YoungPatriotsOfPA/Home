#!/usr/bin/env python3
"""Rebuild Cattaraugus NY's documented minimum GOP committee inventory.

The 55 election districts below were transcribed from the county BOE's
February 20, 2026 enrollment report and reconciled with its November 2026
general-election page. Seven 2026 primary contests establish three seats
and winners in those districts. State law establishes at least two seats
in each other district; current county party rules were not found.

Pass a downloaded copy of the enrollment PDF to verify all 55 district
codes locally before writing. With no argument, the pinned transcription
and seven existing certified result rows are still checked.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'states/ny/committee/cattaraugus-county.json'
ENROLLMENT_URL = 'https://www.cattco.gov/sites/default/files/boe/20260220-Enrollment-Report.pdf'
ENROLLMENT_SHA = 'c6f3c428060be11d96b33cd9f9be7794190b2551bd77ea0a23ca54776cff055f'
GENERAL_URL = 'https://www.cattco.gov/election/2026/general-election'
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
CHECKED = '2026-11-28'

# Municipality, BOE election-district code, display name. Codes 001001,
# etc. encode the city ward in the first three digits.
DISTRICTS = (
    ('Allegany', '000001', 'Town of Allegany District 1'),
    ('Allegany', '000002', 'Town of Allegany District 2'),
    ('Allegany', '000003', 'Town of Allegany District 3'),
    ('Allegany', '000004', 'Town of Allegany District 4'),
    ('Allegany', '000005', 'Town of Allegany District 5'),
    ('Ashford', '000001', 'Town of Ashford District 1'),
    ('Ashford', '000002', 'Town of Ashford District 2'),
    ('Carrollton', '000001', 'Town of Carrollton'),
    ('City Olean', '001001', 'City of Olean Ward 1'),
    ('City Olean', '002001', 'City of Olean Ward 2'),
    ('City Olean', '003001', 'City of Olean Ward 3'),
    ('City Olean', '004001', 'City of Olean Ward 4'),
    ('City Olean', '005001', 'City of Olean Ward 5'),
    ('City Olean', '006001', 'City of Olean Ward 6'),
    ('City Olean', '007001', 'City of Olean Ward 7'),
    ('City Salamanca', '001001', 'City of Salamanca Ward 1'),
    ('City Salamanca', '002001', 'City of Salamanca Ward 2'),
    ('City Salamanca', '003001', 'City of Salamanca Ward 3'),
    ('City Salamanca', '004001', 'City of Salamanca Ward 4'),
    ('City Salamanca', '005001', 'City of Salamanca Ward 5'),
    ('Coldspring', '000001', 'Town of Coldspring'),
    ('Conewango', '000001', 'Town of Conewango'),
    ('Dayton', '000001', 'Town of Dayton'),
    ('East Otto', '000001', 'Town of East Otto'),
    ('Ellicottville', '000001', 'Town of Ellicottville'),
    ('Farmersville', '000001', 'Town of Farmersville'),
    ('Franklinville', '000001', 'Town of Franklinville District 1'),
    ('Franklinville', '000002', 'Town of Franklinville District 2'),
    ('Freedom', '000001', 'Town of Freedom'),
    ('Great Valley', '000001', 'Town of Great Valley District 1'),
    ('Great Valley', '000002', 'Town of Great Valley District 2'),
    ('Hinsdale', '000001', 'Town of Hinsdale'),
    ('Humphrey', '000001', 'Town of Humphrey'),
    ('Ischua', '000001', 'Town of Ischua'),
    ('Leon', '000001', 'Town of Leon'),
    ('Little Valley', '000001', 'Town of Little Valley'),
    ('Lyndon', '000001', 'Town of Lyndon'),
    ('Machias', '000001', 'Town of Machias'),
    ('Mansfield', '000001', 'Town of Mansfield'),
    ('Napoli', '000001', 'Town of Napoli'),
    ('New Albion', '000001', 'Town of New Albion'),
    ('Otto', '000001', 'Town of Otto'),
    ('Perrysburg', '000001', 'Town of Perrysburg'),
    ('Persia', '000001', 'Town of Persia'),
    ('Portville', '000001', 'Town of Portville District 1'),
    ('Portville', '000002', 'Town of Portville District 2'),
    ('Randolph', '000001', 'Town of Randolph District 1'),
    ('Randolph', '000002', 'Town of Randolph District 2'),
    ('Red House', '000001', 'Town of Red House'),
    ('South Valley', '000001', 'Town of South Valley'),
    ('Town of Olean', '000001', 'Town of Olean District 1'),
    ('Town of Olean', '000002', 'Town of Olean District 2'),
    ('Town of Salamanca', '000001', 'Town of Salamanca'),
    ('Yorkshire', '000001', 'Town of Yorkshire District 1'),
    ('Yorkshire', '000002', 'Town of Yorkshire District 2'),
)


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != ENROLLMENT_SHA:
        raise ValueError('Enrollment PDF changed; review before rebuilding')
    raw = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    # Use Active rows so every BOE code is present exactly once. A page
    # heading may interrupt a line, but it does not change the row label.
    found = {(municipality.removeprefix('CountyCattaraugus ').strip(), code)
             for municipality, code in
             re.findall(r'Cattaraugus\s+(.+?)\s+(\d{6})\s+Active', raw)}
    expected = {(municipality, code) for municipality, code, _ in DISTRICTS}
    if found != expected:
        raise ValueError(f'Enrollment PDF differs: missing={expected - found}; extra={found - expected}')


def build():
    assert len(DISTRICTS) == 55
    assert len({(m, c) for m, c, _ in DISTRICTS}) == 55
    assert len({name for _, _, name in DISTRICTS}) == 55
    doc = json.loads(OUT.read_text())
    winners = {row['name']: row for row in doc['precincts'] if
               row['seats'] and all(seat['status'] == 'filled' for seat in row['seats'])}
    assert len(winners) == 7 and all(len(row['seats']) == 3 for row in winners.values())
    assert {name for name in winners} <= {name for _, _, name in DISTRICTS}
    rows = []
    for municipality, code, name in DISTRICTS:
        row = winners.get(name)
        if row is None:
            row = {'name': name, 'seats': [
                {'seat': 'Statutory minimum member 1', 'status': 'unknown'},
                {'seat': 'Statutory minimum member 2', 'status': 'unknown'},
            ]}
        row['election_district_code'] = code
        rows.append(row)
    doc['checked_at'] = CHECKED
    doc['method'] = 'seat_allocation'
    doc['seats_per_precinct'] = None
    doc['sources'] = [s for s in doc['sources'] if s['url'] not in (ENROLLMENT_URL, GENERAL_URL, LAW_URL)] + [
        {'url': ENROLLMENT_URL, 'title': 'Cattaraugus County BOE February 20, 2026 enrollment report: 55 election districts',
         'type': 'district_allocation', 'as_of': '2026-02-20', 'sha256': ENROLLMENT_SHA},
        {'url': GENERAL_URL, 'title': 'Cattaraugus County BOE 2026 general election: all 55 election districts open',
         'type': 'district_allocation', 'as_of': '2026-11-03'},
        {'url': LAW_URL, 'title': 'New York Election Law §2-104: at least two county committee members per election district; county rules may add members',
         'type': 'rules', 'as_of': CHECKED},
    ]
    doc['precincts'] = rows
    doc['totals'] = {'precincts': 55, 'seats': 117, 'filled': 21,
                     'empty': 0, 'empty_no_filer': 0, 'unknown': 96}
    doc['coverage'] = 'partial'
    doc['coverage_note'] = (
        'The BOE reports 55 current election districts. New York law guarantees at least two '
        'Republican county committee seats per district, and seven certified 2026 primary contests '
        'each establish a third seat and three winners. Thus 117 positions are documented at minimum: '
        '21 primary winners and 96 seats of unknown occupancy. County rules may add positions; '
        'current full capacity and vacancies are unverified.'
    )
    doc['notes'] = (
        'The 55 district labels and codes were transcribed from the county BOE February 20, 2026 '
        'enrollment report and checked against the BOE general-election statement that all 55 '
        'districts were open November 3, 2026. The seven vote-for-three 2026 Republican county '
        'committee contests and winners are preserved from the BOE-linked official results. '
        'The other 48 districts are shown at the two-member statutory minimum, with no inference '
        'that any seat is vacant or that two is the exact local allocation. Later appointments, '
        'membership changes, and county party rules remain unverified.'
    )
    return doc


if __name__ == '__main__':
    if len(sys.argv) > 2:
        raise SystemExit('Usage: import-cattaraugus-ny-minimum.py [official-2026-enrollment.pdf]')
    if len(sys.argv) == 2:
        verify_pdf(Path(sys.argv[1]))
    OUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + '\n')
    print('Cattaraugus NY: 55 districts, at least 117 seats, 21 winners, 96 unknown; partial')
