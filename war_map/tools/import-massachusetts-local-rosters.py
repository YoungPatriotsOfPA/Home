#!/usr/bin/env python3
"""Verify two municipal Republican town-committee lists against 2024 capacities.

Download Wilbraham's committee page and Natick's linked member PDF, then run:

  python3 -I war_map/tools/import-massachusetts-local-rosters.py WILBRAHAM.html NATICK.pdf
  python3 -I war_map/tools/import-massachusetts-local-rosters.py WILBRAHAM.html NATICK.pdf --write

The town lists document members, not vacant positions. Associate and honorary
Wilbraham members are excluded. No member names or addresses are published here.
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
WILBRAHAM_URL = 'https://www.wilbraham-ma.gov/310/Republican-Town-Committee'
NATICK_URL = 'https://www.natickma.gov/DocumentCenter/View/17481/Republican-town-committee'
NATICK_DIRECTORY = 'https://www.natickma.gov/970/Election-Results'
WILBRAHAM_NAMES_SHA256 = 'a958639b0bcd156f5e0cddd899646683b05e3cc59b408aa06862bd3b846e33a4'
NATICK_PDF_SHA256 = '2066cff619b3b3eb7103177f241db7eddd1737dd22f15f819e10487c84e5d900'


def wilbraham_count(path):
    page = path.read_text()
    start = page.index('Committee Members</h2>')
    end = page.index('Associate Members</h2>', start)
    section = page[start:end]
    if 'Elected Members</h2>' not in section:
        raise ValueError('Wilbraham elected-member heading missing')
    names = [html.unescape(re.sub(r'<[^>]+>', '', item)).strip()
             for item in re.findall(r'<li[^>]*>(.*?)</li>', section, re.S)]
    digest = hashlib.sha256('\n'.join(names).encode()).hexdigest()
    if len(names) != 27 or len(set(names)) != 27 or digest != WILBRAHAM_NAMES_SHA256:
        raise ValueError(f'Unexpected Wilbraham regular-member list: {len(names)}, {digest}')
    return len(names), digest


def natick_count(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != NATICK_PDF_SHA256:
        raise ValueError(f'Unexpected Natick PDF SHA-256: {digest}')
    text = subprocess.run(['pdftotext', '-layout', str(path), '-'], check=True,
                          text=True, capture_output=True).stdout
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines[:2] != ['Republican Town Committee', 'First               Last                  Address']:
        raise ValueError('Unexpected Natick member-list header')
    if len(lines) != 26 or len(set(lines[2:])) != 24:
        raise ValueError(f'Unexpected Natick member count: {len(lines) - 2}')
    return 24, digest


def update(county_slug, unit_name, count, source, checked_at, note):
    path = ROOT / 'states/ma/committee' / f'{county_slug}.json'
    county = json.loads(path.read_text())
    units = [unit for unit in county['precincts'] if unit['name'] == unit_name]
    if len(units) != 1 or len(units[0]['seats']) != 35:
        raise ValueError(f'{unit_name}: expected one unit with 35 allocated seats')
    unit = units[0]
    if any(seat['status'] not in ('filled', 'unknown') for seat in unit['seats']):
        raise ValueError(f'{unit_name}: unexpected existing seat status')
    for index, seat in enumerate(unit['seats']):
        seat['status'] = 'filled' if index < count else 'unknown'
        seat.pop('holder', None)
    county['sources'] = [old for old in county['sources'] if old['url'] != source['url']]
    county['sources'].append(source)
    county['checked_at'] = checked_at
    county['as_of'] = max(county['as_of'], checked_at)
    county['totals']['filled'] = sum(
        seat['status'] == 'filled' for row in county['precincts'] for seat in row['seats'])
    county['totals']['unknown'] = county['totals']['seats'] - county['totals']['filled']
    marker = ' Municipality roster check: '
    county['notes'] = county['notes'].split(marker)[0] + marker + note
    return path, county


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wilbraham_html', type=Path)
    parser.add_argument('natick_pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    checked_at = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    wilbraham, wilbraham_digest = wilbraham_count(args.wilbraham_html)
    natick, natick_digest = natick_count(args.natick_pdf)
    docs = [
        update('hampden-county', 'Wilbraham Republican Town Committee', wilbraham,
               {'url': WILBRAHAM_URL,
                'title': 'Town of Wilbraham Republican Town Committee member page, undated: 4 officers and 23 elected members; associate and honorary members excluded',
                'type': 'roster', 'as_of': checked_at, 'member_list_sha256': wilbraham_digest},
               checked_at,
               f'Wilbraham town page checked {checked_at} lists 27 distinct regular members in its 35-position allocation; 4 officers and 23 elected members. The page is undated. The remaining 8 positions are unknown, not verified vacant.'),
        update('middlesex-county', 'Natick Republican Town Committee', natick,
               {'url': NATICK_URL,
                'title': 'Town of Natick clerk-hosted Republican Town Committee member PDF, linked under March 5, 2024 presidential primary results; PDF undated and current membership unverified',
                'type': 'roster', 'as_of': '2024-03-05',
                'date_basis': 'Election-page context only; PDF publication date is not stated',
                'sha256': natick_digest,
                'source_directory': NATICK_DIRECTORY},
               checked_at,
               f'Natick clerk-hosted PDF checked {checked_at} lists 24 distinct members in its 35-position 2024 election allocation. The PDF is undated and linked under the March 5, 2024 primary results; membership after that election is unverified. The remaining 11 positions are unknown, not verified vacant.'),
    ]
    print(json.dumps({path.name: doc['totals'] for path, doc in docs}, indent=2))
    if args.write:
        for path, doc in docs:
            path.write_text(json.dumps(doc, indent=1) + '\n')


if __name__ == '__main__':
    main()
