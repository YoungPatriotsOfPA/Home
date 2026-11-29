#!/usr/bin/env python3
"""Check public party pages and record partial Lincoln/Washington ME committee roles.

Usage: python3 -I war_map/tools/import-maine-lincoln-washington.py LINCOLN.html WASHINGTON.html
The source pages must be refreshed and rechecked after each biennial organization.
"""

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'states/me/committee'
CHECKED = '2026-11-28'
LINCOLN_URL = 'https://lincolncountyrepublicans.org/our-leadership-team'
WASHINGTON_URL = 'https://washingtoncountyrepublicancommittee.com/bylaws.html'
HASHES = {
    'lincoln': '13cc799b892417591759d53158743bfd3f2d709c7443a2ddb56061d25010d6ba',
    'washington': '32ac1caa4fe1d98805857aa84eb57a13ead9c125080a7b7109c5cc57e250bbd5',
}


def checked_text(path, county):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != HASHES[county]:
        raise ValueError(f'{county} source changed; inspect and refresh the pinned roster')
    return raw.decode('utf-8', errors='replace')


def add_source(doc, url, title, kind, digest):
    doc['sources'] = [s for s in doc['sources'] if s['url'] != url] + [{
        'url': url, 'title': title, 'type': kind, 'as_of': CHECKED, 'sha256': digest,
    }]


def build_lincoln(html):
    required = ['Chair: Patricia Minerich', 'Vice Chair:', 'Liliana Thelander',
                'Secretary:', 'William Morrison', 'Treasurer:', 'Mary Batakis',
                'Finance Chair:', 'TBA', 'Voting Members of the LCRC are elected by the town committees']
    for token in required:
        if token not in html:
            raise ValueError(f'Lincoln party page missing {token!r}')
    doc = {
        'county': 'Lincoln County', 'checked_at': CHECKED, 'method': 'roster',
        'election': 'County party leadership; full municipal-delegate cycle unverified',
        'as_of': CHECKED, 'sources': [],
        'precincts': [{'name': 'County party leadership roles', 'seats': [
            {'seat': 'Chair', 'status': 'filled'},
            {'seat': 'Vice Chair', 'status': 'filled'},
            {'seat': 'Secretary', 'status': 'filled'},
            {'seat': 'Treasurer', 'status': 'filled'},
            {'seat': 'Finance Chair', 'status': 'unknown'},
        ]}],
        'totals': {'precincts': 1, 'seats': 5, 'filled': 4, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': 1},
        'coverage': 'partial',
        'coverage_note': 'The county party lists four named leaders and labels its finance chair TBA. TBA is treated as unknown, not a confirmed vacancy. Town committees elect additional county voting members under a registration-based formula; their current allocation, occupants, and vacancies are not published here.',
        'notes': 'The party also lists two state committee representatives, excluded from this county-role tally to avoid overlap. The party page was checked November 28, 2026. Its undated leadership listing may change before the next county organization.',
    }
    add_source(doc, LINCOLN_URL, 'Lincoln County Republican Committee current leadership and county membership description', 'roster', HASHES['lincoln'])
    return doc


def build_washington(html):
    required = ['Amended August 14, 2025', 'The officers of the Washington County Republican Committee shall be a Chair, a Vice-Chair, a Secretary, and a Treasurer.',
                'The Washington County State Committeeman and State Committeewoman.',
                'The Chair of each Municipal Republican Committee in Washington County']
    # HTML tags split some sentences; parse visible text with the standard library.
    from html.parser import HTMLParser
    class Text(HTMLParser):
        def __init__(self):
            super().__init__(); self.parts = []
        def handle_data(self, value):
            self.parts.append(value)
    parser = Text(); parser.feed(html)
    visible = ' '.join(' '.join(parser.parts).split())
    for token in required:
        if token not in visible:
            raise ValueError(f'Washington bylaws missing {token!r}')
    doc = json.loads((BASE / 'washington-county.json').read_text())
    doc['checked_at'] = CHECKED
    doc['as_of'] = CHECKED
    doc['method'] = 'seat_allocation'
    doc['precincts'] = [{'name': 'County executive committee roles', 'seats': [
        {'seat': role, 'status': 'unknown'} for role in
        ['Chair', 'Vice Chair', 'Secretary', 'Treasurer', 'State Committeeman', 'State Committeewoman']
    ]}]
    doc['totals'] = {'precincts': 1, 'seats': 6, 'filled': 0, 'empty': 0,
                     'empty_no_filer': 0, 'unknown': 6}
    doc['coverage'] = 'partial'
    doc['coverage_note'] = 'The county bylaws, amended August 2025, establish four county officers and two state committee representatives on its executive committee. Their current occupants are not verified. Additional municipal nominees and ex-officio county voting members depend on registrations and current municipal organizations; full capacity and vacancies are unknown.'
    doc['notes'] = 'The six executive roles are authorized by Articles IV and VI of the county bylaws. No undated name, absence, or presumed vacancy is counted as filled or empty. The 2026 page was checked November 28, 2026.'
    add_source(doc, WASHINGTON_URL, 'Washington County Republican Committee bylaws amended August 14, 2025, Articles III, IV, and VI', 'rules', HASHES['washington'])
    return doc


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: import-maine-lincoln-washington.py LINCOLN.html WASHINGTON.html')
    lincoln = build_lincoln(checked_text(Path(sys.argv[1]), 'lincoln'))
    washington = build_washington(checked_text(Path(sys.argv[2]), 'washington'))
    (BASE / 'lincoln-county.json').write_text(json.dumps(lincoln, indent=2) + '\n')
    (BASE / 'washington-county.json').write_text(json.dumps(washington, indent=2) + '\n')
    print('Maine: Lincoln 5 partial roles, Washington 6 partial roles; vacancies unverified')
