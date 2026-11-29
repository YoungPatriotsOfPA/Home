#!/usr/bin/env python3
"""Compare Oneida County's 2026 BOE district workbook with the committee inventory.

Download the Election District Designating Petition Signature Requirements XLSX
from https://oneidacountynyvotes.gov/enrollment/ and run this script with its path.
The workbook verifies district names, not election results or seat occupancy.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ny/committee/oneida-county.json'
SOURCE_SHA256 = '9769075af40b9c0000289b9cbe4fdc515b01d48525765ebb37170716cc35b9fe'
NS = {'x': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def district_names(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f'2026 district workbook changed: {digest}')
    with zipfile.ZipFile(path) as archive:
        strings_xml = ET.fromstring(archive.read('xl/sharedStrings.xml'))
        strings = [''.join(node.itertext()) for node in strings_xml.findall('x:si', NS)]
        sheet = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
    names = []
    title = None
    for row in sheet.findall('.//x:sheetData/x:row', NS):
        cells = {}
        for cell in row.findall('x:c', NS):
            value = cell.find('x:v', NS)
            if value is None:
                continue
            column = re.match(r'[A-Z]+', cell.attrib['r']).group()
            cells[column] = strings[int(value.text)] if cell.get('t') == 's' else value.text
        if row.get('r') == '1':
            title = cells.get('A')
        if not cells.get('C', '').isdigit():
            continue
        municipality, district = cells['A'].strip(), int(cells['C'])
        ward = cells.get('B')
        names.append(f'{municipality} Ward {int(ward)} District {district}' if ward else
                     f'{municipality} {district}')
    if not title or 'February 20, 2026' not in title:
        raise ValueError('Unexpected district workbook title/date')
    if len(names) != 193 or len(set(names)) != 193:
        raise ValueError(f'Expected 193 unique 2026 districts, found {len(names)}')
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path)
    args = parser.parse_args()
    current = json.loads(COUNTY.read_text())
    recorded = {precinct['name'] for precinct in current['precincts']}
    source = set(district_names(args.workbook))
    if source != recorded:
        raise ValueError(f'District mismatch: source-only={sorted(source-recorded)}, '
                         f'inventory-only={sorted(recorded-source)}')
    print('Oneida 2026 BOE workbook: 193/193 committee districts match; '
          'seat occupancy unchanged and unverified by this source')


if __name__ == '__main__':
    main()
