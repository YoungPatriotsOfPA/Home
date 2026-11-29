#!/usr/bin/env python3
"""Verify Door County's 25 statutory party districts from official public sources.

Pass the Wisconsin DOA 2026 minor-civil-division workbook and Door County's
2025–2026 official directory. Without --write, check the stored inventory;
--write upgrades the 18-municipality partial record with Sturgeon Bay's seven
aldermanic districts. Neither source establishes party committee occupancy.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/wi/committee/door-county.json'
MCD_URL = 'https://doa.wi.gov/DIR/Final_Ests_MCD_2026.xlsx'
MCD_SHA = '9ca8d6282e927708f5018412422729f465fb3d7d69ea9da45cc88ae725b5cbac'
DIRECTORY_URL = 'https://www.co.door.wi.gov/DocumentCenter/View/967/Official-County-Directory--2025-2026?bidId='
DIRECTORY_SHA = '4ad269322b7adb068700bb0f21511eafe4aed2c0089aaf606b6132f81ebe7863'
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
TYPES = {'T': 'Town', 'V': 'Village'}
SEAT = {'seat': 'Election-district committeeman or committeewoman', 'status': 'unknown'}


def check_hash(path, expected):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f'{path}: expected SHA-256 {expected}, got {actual}')


def door_municipalities(path):
    with zipfile.ZipFile(path) as archive:
        strings = [''.join(n.itertext()) for n in ET.fromstring(archive.read('xl/sharedStrings.xml'))]
        sheet = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
    rows = []
    for row in sheet.findall('.//m:sheetData/m:row', NS):
        cells = {}
        for cell in row.findall('m:c', NS):
            value = cell.find('m:v', NS)
            if value is None:
                continue
            column = re.match('[A-Z]+', cell.get('r')).group()
            cells[column] = strings[int(value.text)] if cell.get('t') == 's' else value.text
        if cells.get('D') == 'Door' and cells.get('B', '').startswith(('T ', 'V ', 'C ')):
            rows.append(cells)
    if len(rows) != 19 or any(row.get('C') == '*' for row in rows):
        raise ValueError('Door County DOA municipality list changed')
    city = [row for row in rows if row['B'] == 'C Sturgeon Bay']
    if len(city) != 1 or int(city[0]['F']) != 9646:
        raise ValueError('Sturgeon Bay 2020 Census population changed')
    small = [row for row in rows if row['B'] != 'C Sturgeon Bay']
    if len(small) != 18 or any(int(row['F']) > 7500 for row in small):
        raise ValueError('Door County small-municipality allocation changed')
    return {f"{TYPES[row['B'][0]]} of {row['B'][2:]}" for row in small}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mcd_xlsx', type=Path)
    parser.add_argument('county_directory_pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    check_hash(args.mcd_xlsx, MCD_SHA)
    check_hash(args.county_directory_pdf, DIRECTORY_SHA)
    small = door_municipalities(args.mcd_xlsx)
    text = subprocess.run(['pdftotext', '-layout', str(args.county_directory_pdf), '-'],
                          capture_output=True, text=True, check=True).stdout
    section = text.split('City of Sturgeon Bay .......................... Terms Expire April 2027', 1)
    if len(section) != 2:
        raise ValueError('Official directory Sturgeon Bay section changed')
    districts = {int(n) for n in re.findall(r'Alderperson Dist\. #(\d+)\b', section[1].split('Department Heads – City of Sturgeon Bay', 1)[0])}
    if districts != set(range(1, 8)):
        raise ValueError(f'Official directory does not establish seven aldermanic districts: {districts}')
    city = {f'City of Sturgeon Bay Aldermanic District {n}' for n in districts}
    county = json.loads(COUNTY.read_text())
    if county['county'] != 'Door County':
        raise ValueError('Wrong county record')
    if args.write:
        current = {p['name'] for p in county['precincts']}
        if current not in (small, small | city):
            raise ValueError('Existing Door inventory differs from official municipalities')
        county['precincts'].extend({'name': name, 'seats': [SEAT.copy()]}
                                   for name in sorted(city - current))
        county['totals'] = {'precincts': 25, 'seats': 25, 'filled': 0, 'empty': 0,
                            'empty_no_filer': 0, 'unknown': 25}
        county['coverage'] = 'full'
        county['checked_at'] = '2026-11-28'
        county['coverage_note'] = ('All 25 statutory districts are inventoried: 18 towns/villages from the '
                                   '2026 DOA municipality table and seven City of Sturgeon Bay aldermanic '
                                   'districts from the official 2025–2026 county directory. Occupancy is unverified.')
        county['notes'] = ('Wis. Stat. § 8.17(1)(b) assigns one party committeeperson per statutory '
                           'election district. The 2026 DOA municipality table and January/July LTSB ward '
                           'snapshots verify 18 towns and villages wholly within Door County, each below '
                           '7,500 population. Sturgeon Bay had a 2020 Census population of 9,646; the '
                           'Door County 2025–2026 official directory lists its seven aldermanic districts. '
                           'The complete capacity is therefore 25. The directory names municipal officials, '
                           'not party committeemembers; no party occupancy or vacancies are inferred.')
        county.pop('omitted_municipalities', None)
        county['sources'] = [s for s in county['sources'] if s['url'] != DIRECTORY_URL]
        county['sources'].append({'url': DIRECTORY_URL,
                                  'title': 'Door County official 2025–2026 directory: City of Sturgeon Bay aldermanic districts 1–7',
                                  'type': 'district_allocation', 'as_of': '2026-11-28',
                                  'sha256': DIRECTORY_SHA})
        COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    names = {p['name'] for p in county['precincts']}
    if names != small | city or len(county['precincts']) != 25 or county['coverage'] != 'full':
        raise ValueError('Stored Door inventory is not the 25 verified districts')
    if any(p['seats'] != [SEAT] for p in county['precincts']) or county['totals'] != {
        'precincts': 25, 'seats': 25, 'filled': 0, 'empty': 0, 'empty_no_filer': 0, 'unknown': 25
    }:
        raise ValueError('Stored Door seat capacity or unknown statuses differ')
    print('Door County verified: 18 small municipalities + 7 Sturgeon Bay aldermanic districts; 25 unknown seats')


if __name__ == '__main__':
    main()
