#!/usr/bin/env python3
"""Reconcile Wayne NY's official 2026 ED list with its public town GOP pages.

Usage: python3 -I war_map/tools/import-wayne-ny-committee.py \
  --poll-sites /path/PE26-POLL-SITES.pdf --pages /path/town-pages.json [--write]

The JSON maps 15 lowercase town slugs to downloaded HTML from
https://www.waynecountynygop.org/town-committees/<slug>. The import records
the statutory two-seat minimum per ED, not a certified full allocation.
"""

import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
POLL_URL = 'https://www.waynecountyny.gov/DocumentCenter/View/21806/PE26-POLL-SITES?bidId='
POLL_SHA = '8b46f4e21d187a4e6a9e038daf08f5a5cd74fb244b9bd0d61fe1afda28931736'
PAGE_SHA = '14fe940f3fb5bddca86ea3dd4be5acc066fc4f9ef8d0f19a156ce96aecf4fc7f'
PAGE_BASE = 'https://www.waynecountynygop.org/town-committees/'
DISTRICTS = {
    'arcadia': 10, 'butler': 1, 'galen': 4, 'huron': 2, 'lyons': 5,
    'macedon': 5, 'marion': 4, 'ontario': 6, 'palmyra': 6, 'rose': 2,
    'savannah': 2, 'sodus': 6, 'walworth': 5, 'williamson': 5, 'wolcott': 4,
}


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.in_p = False
        self.current = ''

    def handle_starttag(self, tag, attrs):
        if tag == 'p':
            self.in_p = True
            self.current = ''

    def handle_data(self, data):
        if self.in_p:
            self.current += data

    def handle_endtag(self, tag):
        if tag == 'p' and self.in_p:
            self.parts.append(' '.join(self.current.split()))
            self.in_p = False


def roster(page, town):
    parser = Paragraphs()
    parser.feed(page)
    parts = parser.parts
    if town == 'savannah':
        assert 'No Active Committee' in parts and not any(x.startswith('District ') for x in parts)
        return {}
    starts = [(i, re.match(r'District\s+(\d+):\s*(.*)', item)) for i, item in enumerate(parts)]
    starts = [(i, match) for i, match in starts if match]
    numbers = [int(match.group(1)) for _, match in starts]
    assert numbers == list(range(1, DISTRICTS[town] + 1)), (town, numbers)
    result = {}
    for index, (position, match) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(parts)
        items = [match.group(2)] + parts[position + 1:end]
        items = [x for x in items if x]
        assert len(items) <= 2, (town, numbers[index], items)
        assert all('\n' not in x and len(x) < 80 for x in items)
        result[numbers[index]] = [x for x in items if x.casefold() != 'vacant']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--poll-sites', required=True, type=Path)
    parser.add_argument('--pages', required=True, type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    assert hashlib.sha256(args.poll_sites.read_bytes()).hexdigest() == POLL_SHA, 'Official polling notice changed'
    assert hashlib.sha256(args.pages.read_bytes()).hexdigest() == PAGE_SHA, 'Party-page snapshot changed'
    poll_text = subprocess.check_output(['pdftotext', '-layout', str(args.poll_sites), '-'], text=True)
    pages = json.loads(args.pages.read_text())
    assert set(pages) == set(DISTRICTS)
    assert sum(DISTRICTS.values()) == 67
    for town in DISTRICTS:
        assert re.search(r'\b' + town + r'\b', poll_text, re.I), f'{town} missing from county notice'
    precincts = []
    filled = 0
    seen_members = set()
    for town, district_count in DISTRICTS.items():
        members = roster(pages[town], town)
        for district in range(1, district_count + 1):
            names = members.get(district, [])
            assert len(names) <= 2
            for name in names:
                assert name.casefold() not in seen_members, f'Duplicate member across districts: {name}'
                seen_members.add(name.casefold())
            seats = [
                {'seat': f'Member {i + 1}', 'status': 'filled',
                 'source_url': PAGE_BASE + town, 'source_checked_at': '2026-11-28'}
                for i, name in enumerate(names)
            ]
            seats.extend({'seat': f'Member {i + 1}', 'status': 'unknown'} for i in range(len(names), 2))
            filled += len(names)
            precincts.append({'name': f'{town.title()} District {district}', 'seats': seats})
    assert filled == 96, f'Party roster count changed: {filled}'
    result = {
        'county': 'Wayne County',
        'checked_at': '2026-11-28',
        'method': 'roster',
        'election': 'County Republican committee term; 2026 county primary had no committee contests',
        'as_of': '2026-11-28',
        'seats_per_precinct': None,
        'sources': [
            {'url': 'https://www.nysenate.gov/legislation/laws/ELN/2-104', 'title': 'New York Election Law § 2-104: at least two county committee members per election district; local rules may add members', 'type': 'rules', 'as_of': '2026-11-28'},
            {'url': POLL_URL, 'title': 'Wayne County Board of Elections June 23, 2026 primary polling sites: 67 election districts in 15 towns', 'type': 'rules', 'as_of': '2026-06-23', 'sha256': POLL_SHA},
            {'url': 'https://www.waynecountyny.gov/DocumentCenter/View/22063', 'title': 'Wayne County Board of Elections certified June 23, 2026 primary canvass: no county committee contest', 'type': 'results', 'as_of': '2026-07-01'},
            {'url': 'https://www.waynecountynygop.org/town-committees', 'title': 'Wayne County Republican Committee town committee directory and 15 town rosters', 'type': 'roster', 'as_of': '2026-11-28'},
            {'url': 'https://www.macedonrepublicans.org/', 'title': 'Macedon Republican Committee: two representatives allotted per each of five election districts', 'type': 'rules', 'as_of': '2026-11-28'},
        ] + [
            {'url': PAGE_BASE + town, 'title': f'Wayne County Republican Committee: {town.title()} town committee page', 'type': 'roster', 'as_of': '2026-11-28'}
            for town in DISTRICTS
        ],
        'precincts': precincts,
        'totals': {'precincts': 67, 'seats': 134, 'filled': filled, 'empty': 0, 'empty_no_filer': 0, 'unknown': 134 - filled},
        'coverage': 'partial',
        'coverage_note': 'The official 2026 polling notice establishes 67 election districts. State law guarantees at least two county committee positions in each, so 134 is a minimum, not a certified full allocation; county rules may add members. Names currently published on 14 town GOP pages are marked filled at the website check date. Savannah says it has no active committee. Undated “Vacant” labels and missing names remain unknown, not confirmed current vacancies.',
        'notes': 'The 15 public town pages were saved together and checked November 28, 2026 (combined HTML snapshot SHA-256 ' + PAGE_SHA + '). The page for Savannah lists no active committee despite its two official election districts. Published names establish only the party website roster at the check date; no 2026 committee election certification or county rule limiting every district to exactly two positions was found. Town chair roles may overlap district representatives and are not double-counted. The BOE 2026 certified primary results contain no county committee contests. Additional positions and later membership changes remain unverified.'
    }
    print(f'Wayne NY: 67 districts, at least 134 seats, {filled} party-listed names, {134 - filled} unknown')
    if args.write:
        target = ROOT / 'states/ny/committee/wayne-county.json'
        target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
        print('Wrote', target)
    else:
        target = ROOT / 'states/ny/committee/wayne-county.json'
        if target.exists():
            existing = json.loads(target.read_text())
            assert existing == result, 'Existing Wayne file differs; review before updating'


if __name__ == '__main__':
    main()
