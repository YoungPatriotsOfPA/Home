#!/usr/bin/env python3
"""Check Iron County's 2026 municipality set against the statutory seat inventory.

Download the county's cited April 7, 2026 election report and run:
  python3 -I war_map/tools/verify-iron-wi-districts.py report.pdf
Recheck the statute, county population, and municipality directory after elections.
This report does not identify committee members or vacancies.
"""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/wi/committee/iron-county.json'
SHA256 = '713c0a16922c511312d70c6f841f66a0c4848b7c8d072acae4299cffc96a6bbe'
MUNICIPALITIES = {
    'ANDERSON', 'CAREY', 'GURNEY', 'KIMBALL', 'KNIGHT', 'MERCER',
    'OMA', 'PENCE', 'SAXON', 'SHERMAN', 'MONTREAL', 'HURLEY',
}


def verify(pdf):
    actual = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if actual != SHA256:
        raise ValueError(f'Iron County report SHA-256 changed: {actual}')
    body = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], check=True,
                          text=True, capture_output=True).stdout
    headings = {page.splitlines()[0].strip() for page in body.split('\f')
                if page.strip() and page.splitlines()[0].strip().isalpha()
                and 'TOTAL VOTERS' in '\n'.join(page.splitlines()[:3])}
    if headings != MUNICIPALITIES:
        raise ValueError(f'Iron County municipality mismatch: {headings ^ MUNICIPALITIES}')
    county = json.loads(COUNTY.read_text())
    mapped = {row['name'].split(' of ', 1)[1].upper() for row in county['precincts']}
    if mapped != headings or county['totals']['seats'] != 12 or county['coverage'] != 'full':
        raise ValueError('Iron County map inventory differs from the report')
    if any(row['seats'] != [{'seat': 'Election-district committeeman or committeewoman',
                            'status': 'unknown'}] for row in county['precincts']):
        raise ValueError('Iron County seat status changed without committee evidence')
    print('Iron County: 12 municipalities match the pinned 2026 county report; occupants unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: verify-iron-wi-districts.py report.pdf')
    verify(Path(sys.argv[1]))
