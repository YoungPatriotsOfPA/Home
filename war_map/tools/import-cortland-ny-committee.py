#!/usr/bin/env python3
"""Reconcile Cortland County's official district list and 2026 primary workbook.

Save the county's Election Districts PDF and PRIMARY ELECTION 2026 workbook,
then run this script with those paths. Add --write after reviewing changes.
The county committee's own rule or party call is still needed to establish
whether its allocation exceeds the state-law minimum of two per district.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'states/ny/committee/cortland-county.json'
DISTRICTS_URL = 'https://www.cortlandcountyny.gov/DocumentCenter/View/162/Election-Districts'
DISTRICTS_SHA = '0a6d4d1e60439a3f10b9ba26d4ee9a3b07c413487d53c2c6eb9a99f59fa043d6'
RESULTS_URL = 'https://cortlandcountyny.gov/DocumentCenter/View/22521/PRIMARY-ELECTION-2026'
RESULTS_SHA = '76e3630b79a78862b63630bea3a088c9d405983b749918479d800ba3191f2c62'
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
CHECKED = '2026-11-28'
TOWNS = ('Preble', 'Scott', 'Homer', 'Cortlandville', 'Harford', 'Virgil',
         'Lapeer', 'Marathon', 'Cuyler', 'Solon', 'Truxton', 'Cincinnatus',
         'Freetown', 'Taylor', 'Willet')


def checked(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Unexpected source edition: {path}')


def district_names(path):
    checked(path, DISTRICTS_SHA)
    text = subprocess.run(['pdftotext', '-layout', str(path), '-'],
                          check=True, capture_output=True, text=True).stdout
    if 'Cortland County Election Districts' not in text or \
       not re.search(r'Senate District \(51 ED.s\)', text):
        raise ValueError('Expected 51-district county BOE list')
    city, towns = set(), set()
    pattern = re.compile(r'\b(' + '|'.join(TOWNS) + r')\s+ED\s*(\d+)\b')
    for line in text.splitlines():
        left, right = line[:60], line[60:]
        city_match = re.search(r'Ward\s+(\d+)\s+ED\s*(\d+)', left)
        town_match = pattern.search(right)
        if city_match:
            city.add(f'City of Cortland Ward {int(city_match[1])} ED {int(city_match[2])}')
        if town_match:
            towns.add(f'{town_match[1]} District {int(town_match[2])}')
    if len(city) != 25 or len(towns) != 26 or len(city | towns) != 51:
        raise ValueError(f'County district list changed: {len(city)} city, {len(towns)} towns')
    return sorted(city | towns)


def workbook_cells(path, sheet_number):
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    with ZipFile(path) as archive:
        strings_root = ElementTree.fromstring(archive.read('xl/sharedStrings.xml'))
        strings = [''.join(node.itertext()) for node in strings_root.findall(f'{ns}si')]
        sheet_root = ElementTree.fromstring(
            archive.read(f'xl/worksheets/sheet{sheet_number}.xml'))
    cells = {}
    for cell in sheet_root.iter(f'{ns}c'):
        value = cell.find(f'{ns}v')
        if value is None or value.text is None:
            continue
        cells[cell.attrib['r']] = strings[int(value.text)] if cell.get('t') == 's' else int(value.text)
    return cells


def current_district_names(path):
    checked(path, RESULTS_SHA)
    cells = workbook_cells(path, 1)
    if cells.get('A2') != 'Primary Election, June 23, 2026 - Cortland County':
        raise ValueError('Expected official 2026 primary workbook')
    names = set()
    for row in range(6, 31):
        value = cells.get(f'B{row}')
        match = re.fullmatch(r'Ward (\d+) ED (\d+)', value or '')
        if not match:
            raise ValueError(f'2026 city election district changed at row {row}')
        names.add(f'City of Cortland Ward {int(match[1])} ED {int(match[2])}')
    for row in range(37, 63):
        value = cells.get(f'B{row}')
        match = re.fullmatch(r'([A-Za-z]+)(?:-(\d+))?', value or '')
        if not match or match[1] not in TOWNS:
            raise ValueError(f'2026 town election district changed at row {row}')
        names.add(f'{match[1]} District {int(match[2] or 1)}')
    if len(names) != 51:
        raise ValueError(f'Expected 51 distinct current 2026 election districts; got {len(names)}')
    return sorted(names)


def winners(path):
    checked(path, RESULTS_SHA)
    cells = workbook_cells(path, 3)
    expected = [
        (6, 7, 'Preble District 1', 'L.D. 8', 'Preble',
         [('Robert H. Pitman', 59), ('Blaise T. Knapp', 56)]),
        (10, 11, 'Cortlandville District 2', 'L.D. 11', 'Cortlandville-2',
         [('Budd W. Rigg', 29), ('Angelo D. Catalano', 24)]),
    ]
    out = {}
    for heading_row, votes_row, district, legislative, result_district, pair in expected:
        heading = [cells.get(f'{col}{heading_row}') for col in ('AD', 'AE', 'AF')]
        votes = [cells.get(f'{col}{votes_row}') for col in ('AD', 'AE', 'AF')]
        if cells.get(f'C{heading_row - 1}') != 'County Committee (Republican) -  Early Voting' or \
           cells.get(f'A{votes_row}') != legislative or \
           cells.get(f'B{votes_row}') != result_district or \
           sorted(zip(heading, votes), key=lambda row: row[1], reverse=True)[:2] != pair or \
           cells.get(f'AG{votes_row}') != 0:
            raise ValueError(f'{district}: official committee result changed')
        out[district] = [name for name, _ in pair]
    return out


def build(districts_pdf, results_workbook):
    districts = district_names(districts_pdf)
    if districts != current_district_names(results_workbook):
        raise ValueError('Undated county district list differs from 2026 primary workbook')
    elected = winners(results_workbook)
    precincts = []
    for district in districts:
        names = elected.get(district, [])
        seats = []
        for index in (0, 1):
            seat = {'seat': f'Member {index + 1}',
                    'status': 'filled' if index < len(names) else 'unknown'}
            if index < len(names):
                seat.update(holder=names[index], source_url=RESULTS_URL,
                            source_checked_at=CHECKED)
            seats.append(seat)
        precincts.append({'name': district, 'seats': seats})
    return {
        'county': 'Cortland County', 'checked_at': CHECKED,
        'method': 'election_results',
        'election': 'June 23, 2026 Republican Primary; current party allocation unverified',
        'as_of': '2026-06-23', 'seats_per_precinct': 2,
        'sources': [
            {'url': DISTRICTS_URL,
             'title': 'Cortland County BOE election-district list; undated PDF still posted November 28, 2026, with 51 districts',
             'type': 'district_allocation', 'as_of': CHECKED, 'sha256': DISTRICTS_SHA},
            {'url': RESULTS_URL,
             'title': 'Cortland County BOE official 2026 primary workbook; all 51 district rows and two contested Republican committee districts',
             'type': 'results', 'as_of': '2026-06-23', 'sha256': RESULTS_SHA},
            {'url': LAW_URL,
             'title': 'New York Election Law §2-104: at least two county committee members per election district, with possible additions under county rules',
             'type': 'rules', 'as_of': CHECKED},
        ],
        'precincts': precincts,
        'totals': {'precincts': 51, 'seats': 102, 'filled': 4,
                   'empty': 0, 'empty_no_filer': 0, 'unknown': 98},
        'coverage': 'partial',
        'coverage_note': 'The official 2026 primary workbook lists all 51 election districts, matching the posted BOE district list. State law sets at least two committee members in each, so 102 positions are a lower bound. The workbook identifies four election winners in two contested districts. The county party may authorize additional positions; uncontested winners, current membership, and vacancies remain unverified.',
        'notes': 'The county election-history page now links the official primary workbook at document 22521. The older document 7023 link redirects to the 2026 general election and was removed as a source. The undated BOE district list matches all 51 district labels in the 2026 primary workbook. New York Election Law §2-104 establishes a two-member minimum, not the complete party-specific allocation. Only the two highest candidates in each contested vote-for-two Republican committee contest are counted as filled at the election source date; later changes are not captured. The remaining minimum positions are unknown, and this partial county count is excluded from statewide totals.'
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('districts_pdf', type=Path)
    parser.add_argument('results_workbook', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc = build(args.districts_pdf, args.results_workbook)
    current = json.loads(OUTPUT.read_text())
    if args.write:
        old_totals = {
            'precincts': 2, 'seats': 4, 'filled': 4,
            'empty': 0, 'empty_no_filer': 0, 'unknown': 0,
        }
        old_ok = current['totals'] == old_totals and [
            p['name'] for p in current['precincts']
        ] == ['Preble', 'Cortlandville District 2'] and all(
            s['status'] == 'filled' and not s.get('holder')
            for p in current['precincts'] for s in p['seats']
        )
        allowed = old_ok or (
            current['totals'] == doc['totals'] and
            current['precincts'] == doc['precincts'] and
            current['sources'][1]['url'] == RESULTS_URL
        )
        if current['county'] != 'Cortland County' or current['coverage'] != 'partial' or not allowed:
            raise ValueError('Existing Cortland seat evidence needs manual reconciliation')
        OUTPUT.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    elif current != doc:
        raise ValueError('Stored Cortland record differs; review and run --write')
    print('Cortland: 51 districts, 102 minimum seats; four election winners, 98 occupancy unknown')


if __name__ == '__main__':
    main()
