#!/usr/bin/env python3
"""Build Madison County NY's 2026 Republican county committee seat inventory.

Download the official Board of Elections offices-up PDF and county election-day
poll-site HTML named below, then run:

  python3 -I war_map/tools/import-madison-ny-committee.py OFFICES.pdf POLL-SITES.html
  python3 -I war_map/tools/import-madison-ny-committee.py OFFICES.pdf POLL-SITES.html --write

The sources establish 2 elected positions in each of 53 current election
districts. They do not identify winners or current occupants.
"""

import argparse
from datetime import datetime
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'states/ny/committee/madison-county.json'
OFFICES_URL = 'https://www.madisoncounty.ny.gov/DocumentCenter/View/30074/Offices-up-2026-final'
OFFICES_SHA256 = 'fbe4c58331ad728fe254c263f56821a964e8a25faf132f054e45b2baa690a35c'
POLL_SITES_URL = 'https://www.madisoncounty.ny.gov/2131/POLL-SITES'
UNITS_SHA256 = 'bbe18b37d9893afec8f48707cfccd9bececf662fd261356216a492f4f2671007'


def committee_capacity(pdf):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != OFFICES_SHA256:
        raise ValueError(f'Unexpected offices-up PDF SHA-256: {digest}')
    text = subprocess.run(['pdftotext', '-layout', str(pdf), '-'],
                          check=True, text=True, capture_output=True).stdout
    if 'MADISON COUNTY OFFICES UP' not in text or '2/11/2026' not in text:
        raise ValueError('Unexpected Madison County offices-up report')
    if len(re.findall(r'^Republican County Committee\s+2 members/district\s+Rep\s+2 year', text, re.M)) != 1:
        raise ValueError('Republican committee capacity or term changed')
    return digest


def election_districts(page):
    source = page.read_text()
    if '53 Election Districts | 32 Poll Sites' not in source:
        raise ValueError('Official poll-site district total changed')
    section = source.split('Madison County Election Day Poll Sites</h2>', 1)[1].split(
        '53 Election Districts | 32 Poll Sites', 1)[0]
    units = []
    for town, rows in re.findall(r'<h3 class="subhead2">([^<]+)</h3><ul>(.*?)</ul>', section, re.S):
        for item in re.findall(r'<li>(.*?)</li>', rows, re.S):
            label = item.split(':', 1)[0]
            if not re.match(r'^Districts?\s+\d', label):
                raise ValueError(f'Unexpected poll-site district label: {label}')
            units.extend((html.unescape(town), int(n)) for n in re.findall(r'\d+', label))
    units.sort()
    digest = hashlib.sha256('\n'.join(f'{town}:{number}' for town, number in units).encode()).hexdigest()
    if len(units) != 53 or len(set(units)) != 53 or len({town for town, _ in units}) != 16 or digest != UNITS_SHA256:
        raise ValueError(f'Unexpected current Madison election districts: {len(units)}, {digest}')
    return units, digest


def build(pdf, page):
    offices_hash = committee_capacity(pdf)
    units, units_hash = election_districts(page)
    checked_at = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    return {
        'county': 'Madison County', 'checked_at': checked_at,
        'method': 'seat_allocation',
        'election': '2026 Republican county committee election; two-year elected term',
        'as_of': checked_at, 'seats_per_precinct': 2,
        'sources': [
            {'url': OFFICES_URL,
             'title': 'Madison County Board of Elections 2026 offices-up list: Republican County Committee, two members per district, two-year term',
             'type': 'rules', 'as_of': '2026-02-11', 'sha256': offices_hash},
            {'url': POLL_SITES_URL,
             'title': 'Madison County Board of Elections current election-day poll sites: 53 election districts in 16 municipalities',
             'type': 'source_directory', 'as_of': checked_at, 'unit_list_sha256': units_hash},
        ],
        'precincts': [
            {'name': f'{town} District {number}', 'seats': [
                {'seat': 'Member 1', 'status': 'unknown'},
                {'seat': 'Member 2', 'status': 'unknown'}]}
            for town, number in units
        ],
        'totals': {'precincts': 53, 'seats': 106, 'filled': 0,
                   'empty': 0, 'empty_no_filer': 0, 'unknown': 106},
        'coverage': 'full',
        'coverage_note': 'The county election office specifies two elected Republican county committee members per district; its current poll-site page enumerates all 53 districts. This is the full elected-seat allocation, not a membership roster.',
        'notes': 'The February 2026 county offices-up list establishes two Republican county committee positions per election district for a two-year term. The county poll-site page enumerates 53 current districts and prints that total. Neither source verifies who won, whether a write-in qualified, or later appointments, so all 106 occupancy statuses remain unknown. The county map polygons are not used to infer committee seats.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('offices_pdf', type=Path)
    parser.add_argument('poll_sites_html', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    document = build(args.offices_pdf, args.poll_sites_html)
    print(json.dumps(document['totals'], indent=2))
    if args.write:
        OUTPUT.write_text(json.dumps(document, indent=2) + '\n')


if __name__ == '__main__':
    main()
