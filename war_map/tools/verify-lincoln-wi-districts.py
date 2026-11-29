#!/usr/bin/env python3
"""Reconcile Lincoln WI's statutory districts and separate party leadership.

Save the 2026 DOA MCD workbook, January and July LTSB ward JSON snapshots,
and https://rplcwi.com/executive-committee- as HTML. Run this script with
--mcd, --january, --july, and --roster; add --write after review. The ten
executive leaders do not establish occupancy of the 25 district positions.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/wi/committee/lincoln-county.json'
BUILDER = ROOT / 'tools/build-wisconsin-statutory-districts.py'
ROSTER_URL = 'https://rplcwi.com/executive-committee-'
ROSTER_SHA = 'f34e3bca1470911b2987c5c48c791c97ff52f6dd73a33cd29d4a8f75a0ea9850'
CHECKED = '2026-11-28'
LEADERS = [
    ('Jay Downey', 'Chair'),
    ('Greg Hartwig', 'Vice Chair'),
    ('Jon Weiler', 'Second Vice Chair'),
    ('Ursula Sterns', 'Secretary'),
    ('Lori Downey', 'Treasurer'),
    ('Landis Holdorf', 'Member at Large 1'),
    ('Dylan Anderson', 'Member at Large 2'),
    ('Randy Detert', 'Member at Large 3'),
    ('Riley Anderson', 'Young Republican Representative'),
    ('Calvin Callahan', 'Member at Large 4'),
]


class Headings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tag = None
        self.buffer = ''
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag in ('h2', 'h3', 'p'):
            self.tag = tag
            self.buffer = ''

    def handle_data(self, text):
        if self.tag:
            self.buffer += text

    def handle_endtag(self, tag):
        if tag == self.tag:
            value = ' '.join(self.buffer.split())
            if value:
                self.items.append((tag, value))
            self.tag = None


def checked(path, sha):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f'Source checksum changed: {path}')
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('mcd', 'january', 'july', 'roster'):
        parser.add_argument('--' + arg, required=True, type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()

    spec = importlib.util.spec_from_file_location('wi_statutory', BUILDER)
    wi = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wi)
    checked(args.mcd, wi.MCD_SHA)
    checked(args.january, wi.JAN_SHA)
    checked(args.july, wi.JUL_SHA)
    roster = checked(args.roster, ROSTER_SHA).decode('utf-8')
    page = Headings()
    page.feed(roster)
    beginning = page.items.index(('h2', 'Lincoln County GOP Executive Committee'))
    entries = page.items[beginning + 1:beginning + 21]
    if len(entries) != 20 or any(entries[i][0] != 'h3' or entries[i + 1][0] != 'p'
                                 for i in range(0, 20, 2)):
        raise ValueError('Lincoln executive page structure changed')
    source_pairs = [(entries[i][1], entries[i + 1][1]) for i in range(0, 20, 2)]
    expected_source_roles = [
        'Chairman', 'Vice-Chairman', 'Second Vice-Chairman', 'Secretary',
        'Treasurer', 'Member at Large', 'Member at Large', 'Member at Large',
        'Young Republican Representative', 'Member at Large',
    ]
    if source_pairs != list(zip((name for name, _ in LEADERS), expected_source_roles)):
        raise ValueError(f'Lincoln party leadership changed: {source_pairs}')

    rows = [r for r in wi.spreadsheet_rows(args.mcd)
            if r.get('D') == 'Lincoln' and r.get('B', '').startswith(('T ', 'V ', 'C '))
            and r.get('F')]
    january, july = wi.ward_sets(args.january), wi.ward_sets(args.july)
    january_alder, july_alder = wi.alder_sets(args.january), wi.alder_sets(args.july)
    kept, cities, omitted = wi.partial_rows('Lincoln', rows, january, july,
                                            january_alder, july_alder)
    if len(rows) != 18 or len(kept) != 18 or omitted or \
       cities != {('C', 'merrill'): [f'{i:02d}' for i in range(1, 9)]}:
        raise ValueError('Lincoln 2026 municipality or Merrill aldermanic districts changed')
    expected = wi.build('Lincoln', rows, cities)
    if expected['totals'] != {'precincts': 25, 'seats': 25, 'filled': 0,
                              'empty': 0, 'empty_no_filer': 0, 'unknown': 25}:
        raise ValueError('Lincoln statutory district count changed')
    expected['sources'].append({
        'url': ROSTER_URL,
        'title': 'Lincoln County GOP executive leaders; separate from statutory district committeepersons',
        'type': 'roster', 'as_of': CHECKED, 'sha256': ROSTER_SHA,
    })
    for source, digest in ((wi.JAN_URL, wi.JAN_SHA), (wi.JUL_URL, wi.JUL_SHA)):
        next(s for s in expected['sources'] if s['url'] == source)['sha256'] = digest
    expected['verified_leadership'] = [
        {'role': role, 'name': name, 'source_url': ROSTER_URL, 'checked_at': CHECKED}
        for name, role in LEADERS
    ]
    expected['coverage_note'] += (' Ten named county party executive leaders are shown '
                                  'separately; their district-seat occupancy is unverified.')
    expected['notes'] += (' The Lincoln GOP executive page lists five officers, four members '
                          'at large, and a Young Republican representative. Wis. Stat. '
                          '§ 8.17(5)(a)-(b) distinguishes the county committee district '
                          'members from officer roles, which may be held by the same people. '
                          'The undated party page checked November 28, 2026 does not identify '
                          'which, if any, statutory district positions its leaders hold.')

    current = json.loads(COUNTY.read_text())
    if current != expected:
        if current['county'] != 'Lincoln County' or current.get('coverage') != 'partial' or \
           current['totals'] != {'precincts': 1, 'seats': 10, 'filled': 10,
                                 'empty': 0, 'empty_no_filer': 0, 'unknown': 0} or \
           current['sources'][0]['url'] != ROSTER_URL:
            raise ValueError('Existing Lincoln record has other evidence; reconcile manually')
        if not args.write:
            raise ValueError('Lincoln record needs reviewed --write update')
        COUNTY.write_text(json.dumps(expected, indent=2, ensure_ascii=False) + '\n')
    print('Lincoln: 25 complete statutory district positions, all unknown; 10 leaders separate')


if __name__ == '__main__':
    main()
