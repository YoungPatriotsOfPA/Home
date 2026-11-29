#!/usr/bin/env python3
"""Build the sourced partial Capitol CT town-committee inventory.

Usage: python3 -I war_map/tools/import-capitol-ct-committee.py EAST_HARTFORD.pdf SOUTH_WINDSOR.pdf
Save the town-clerk notices from the URLs below. Their endorsement counts do
not prove election, current membership, or vacancy.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'states/ct/committee/capitol-planning-region.json'
CHECKED = '2026-11-28'
EAST_URL = 'https://www.easthartfordct.gov/sites/g/files/vyhlif9241/f/news/town_committee_legal_notice_rep_2026.pdf'
EAST_SHA = '953cfce1914006b700ddbfd83168a53f4beb500e6f36777189b0bb0a45e14959'
SOUTH_URL = 'https://www.southwindsor-ct.gov/DocumentCenter/View/19171/Republican-Town-Committee-Party-Endorsed-Candidates'
SOUTH_SHA = '6e5970ddd6dca6416c7f467f883f6bed028ef6d4145713d118c9bd0cd2111218'
EAST_ALLOCATION = [(8, 5), (7, 2), (5, 4), (9, 3), (9, 5), (10, 9), (12, 5)]


def verified_text(path, expected_sha):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_sha:
        raise ValueError(f'Source changed; inspect before refreshing: {path}')
    return subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)


def check_east(text):
    if 'Town of East Hartford' not in text or 'Town Committee members to be elected' not in text:
        raise ValueError('East Hartford Republican notice missing')
    rows = [(int(a), int(b), int(c)) for a, b, c in re.findall(
        r'^\s*(\d+)\s+(\d+)\s+(\d+)(?:st|nd|rd|th) District\s*$', text, re.M)]
    expected = [(seats, endorsed, district) for district, (seats, endorsed)
                in enumerate(EAST_ALLOCATION, 1)]
    if rows != expected or sum(x[0] for x in rows) != 60 or sum(x[1] for x in rows) != 33:
        raise ValueError(f'East Hartford allocation changed: {rows}')


def check_south(text):
    flat = ' '.join(text.split())
    if ('TOWN OF SOUTH WINDSOR' not in text or
            'SATURDAY, JANUARY 10, 2026' not in text or
            'A certified list of 46 Republican party-endorsed candidates' not in flat or
            'rules, is 55.' not in flat):
        raise ValueError('South Windsor 55-position allocation changed')


def unit(name, count):
    return {'name': name, 'seats': [
        {'seat': f'Town committee member {n}', 'status': 'unknown'}
        for n in range(1, count + 1)]}


def build(east_pdf, south_pdf):
    check_east(verified_text(east_pdf, EAST_SHA))
    check_south(verified_text(south_pdf, SOUTH_SHA))
    precincts = [unit(f'East Hartford District {district}', seats)
                 for district, (seats, _) in enumerate(EAST_ALLOCATION, 1)]
    precincts.append(unit('South Windsor Republican Town Committee at-large', 55))
    doc = {
        'county': 'Capitol Planning Region',
        'checked_at': CHECKED,
        'method': 'seat_allocation',
        'election': '2026 Republican town committee selections in East Hartford and South Windsor',
        'as_of': CHECKED,
        'seats_per_precinct': None,
        'sources': [
            {'url': EAST_URL, 'title': 'East Hartford Town Clerk 2026 Republican town committee legal notice: seven districts, 60 positions, 33 endorsed candidates',
             'type': 'district_allocation', 'as_of': CHECKED, 'sha256': EAST_SHA},
            {'url': SOUTH_URL, 'title': 'South Windsor Town Clerk January 10, 2026 Republican town committee legal notice: 55 positions, 46 endorsed candidates',
             'type': 'district_allocation', 'as_of': '2026-01-10', 'sha256': SOUTH_SHA},
        ],
        'precincts': precincts,
        'totals': {'precincts': 8, 'seats': 115, 'filled': 0, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': 115},
        'coverage': 'partial',
        'coverage_note': 'East Hartford has 60 authorized Republican town committee positions across seven districts; South Windsor has 55 at-large positions. Other Capitol Planning Region towns are not inventoried. All occupants and vacancies remain unverified.',
        'notes': 'The East Hartford clerk notice lists 33 party-endorsed candidates; the South Windsor notice lists 46. These notices establish the positions to be elected, not who won or currently serves. No unendorsed position is treated as vacant. Sources checked November 28, 2026.',
    }
    OUT.write_text(json.dumps(doc, indent=1) + '\n')
    return doc


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: import-capitol-ct-committee.py EAST_HARTFORD.pdf SOUTH_WINDSOR.pdf')
    data = build(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"Capitol CT: {data['totals']['seats']} positions in two towns; all occupants unknown")
