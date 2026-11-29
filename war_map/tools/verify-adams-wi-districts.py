#!/usr/bin/env python3
"""Verify Adams County's statutory GOP district inventory against public sources.

Download the three sources to the paths below, then run this script. The file
hashes pin the exact source editions used for this 2026 inventory.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MCD = Path('/private/tmp/wi_2026_mcd.xlsx')
MUNI = Path('/private/tmp/wi_2026_muni.xlsx')
NOTICE = Path('/private/tmp/wi_adams_apr2026_notice.pdf')
EXPECTED_HASHES = {
    MCD: '9ca8d6282e927708f5018412422729f465fb3d7d69ea9da45cc88ae725b5cbac',
    MUNI: 'e5e6a085e1025fb9915450abe7db52ea2740d48ff6bf23aae4457f9481019d74',
    NOTICE: 'ddb6ff6e0760e498f2adc93c6d18eb7d3b1def153d0459909fc0445f0eeef8e8',
}
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def spreadsheet_rows(path):
    with zipfile.ZipFile(path) as archive:
        strings = [''.join(node.itertext()) for node in ET.fromstring(archive.read('xl/sharedStrings.xml'))]
        sheet = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
    for row in sheet.findall('.//m:sheetData/m:row', NS):
        values = {}
        for cell in row.findall('m:c', NS):
            value = cell.find('m:v', NS)
            if value is None:
                continue
            column = re.match('[A-Z]+', cell.get('r')).group()
            values[column] = strings[int(value.text)] if cell.get('t') == 's' else value.text
        yield values


def main():
    for path, expected in EXPECTED_HASHES.items():
        assert path.exists(), f'Download source first: {path}'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, f'Source changed: {path}'
    source = [row for row in spreadsheet_rows(MCD) if row.get('D') == 'Adams' and row.get('B', '').startswith(('T ', 'V ', 'C '))]
    assert len(source) == 20, f'Expected 20 municipalities, got {len(source)}'
    assert all(int(row['F']) <= 7500 for row in source), 'A municipality exceeds the statutory threshold'
    whole_city = [row for row in spreadsheet_rows(MUNI) if row.get('C') == 'C' and row.get('D') == 'Wisconsin Dells']
    assert len(whole_city) == 1 and int(whole_city[0]['G']) == 2942, 'Wisconsin Dells whole-city population changed'
    expected_names = {{'T': 'Town', 'V': 'Village', 'C': 'City'}[row['B'][0]] + ' of ' + row['B'][2:] for row in source}
    data = json.loads((ROOT / 'states/wi/committee/adams-county.json').read_text())
    actual_names = [row['name'] for row in data['precincts']]
    assert len(actual_names) == len(set(actual_names)) == 19 and set(actual_names) == expected_names - {'City of Wisconsin Dells'}
    assert data['totals'] == {'precincts': 19, 'seats': 19, 'filled': 0, 'empty': 0, 'empty_no_filer': 0, 'unknown': 19}
    assert data['coverage'] == 'partial', 'Cross-county Wisconsin Dells cannot be assigned to a county committee without residence evidence'
    assert all(row['seats'] == [{'seat': 'Election-district committeeman or committeewoman', 'status': 'unknown'}] for row in data['precincts'])
    notice = subprocess.check_output(['pdftotext', '-layout', str(NOTICE), '-'], text=True)
    notice = re.sub(r'[^a-z0-9]+', ' ', notice.lower())
    for name in expected_names - {'City of Wisconsin Dells'}:
        assert re.sub(r'[^a-z0-9]+', ' ', name.lower()) in notice, f'Missing in county notice: {name}'
    assert 'city of wis dells ward 5 9' in notice, 'Wisconsin Dells missing in county notice'
    print('Adams County: 19 county-specific districts, Wisconsin Dells recorded separately at state level')


if __name__ == '__main__':
    main()
