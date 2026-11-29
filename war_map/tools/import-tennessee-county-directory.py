#!/usr/bin/env python3
"""Create source-directory-only TN county CEC records from the state GOP directory.

Save https://tngop.org/find-your-county-gop as an HTML file, then run:
  python3 war_map/tools/import-tennessee-county-directory.py directory.html
Add --write to create missing county files. This does not infer committee seats,
holders, vacancies, or a county chair from a directory contact. Refresh the
snapshot checksum and checked date after the directory changes.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / 'states/tn/index.json'
OUT = ROOT / 'states/tn/committee'
SOURCE_URL = 'https://tngop.org/find-your-county-gop'
SOURCE_SHA256 = 'b58b5a980f9915214b87d4ec5473f40fa0e238ee74a9abb4af350d5459e401b1'
CHECKED_AT = '2026-11-28'
RULES_URL = 'https://tngop.org/tngop-bylaws-'


class Directory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_heading = False
        self.heading = ''
        self.current = None
        self.sections = {}

    def handle_starttag(self, tag, attrs):
        if tag == 'h3':
            self.in_heading = True
            self.heading = ''

    def handle_data(self, data):
        if self.in_heading:
            self.heading += data
        elif self.current:
            self.sections[self.current] += data + ' '

    def handle_endtag(self, tag):
        if tag == 'h3' and self.in_heading:
            name = self.heading.strip()
            if name in self.sections:
                raise ValueError(f'Duplicate county heading: {name}')
            self.current = name
            self.sections[name] = ''
            self.in_heading = False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory_html', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    html = args.directory_html.read_bytes()
    digest = hashlib.sha256(html).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f'Directory snapshot changed: {digest}')
    page = Directory()
    page.feed(html.decode('utf-8'))
    index = json.loads(INDEX.read_text())
    counties = {row['name']: row['slug'] for row in index['counties']}
    if len(counties) != 95 or set(page.sections) != set(counties):
        raise ValueError(f'Directory headings do not match all 95 Tennessee counties: '
                         f'missing {sorted(set(counties) - set(page.sections))}, '
                         f'extra {sorted(set(page.sections) - set(counties))}')
    if 'No county party established' not in page.sections['Scott County']:
        raise ValueError('Scott County directory caveat changed')
    if 'VACANT' not in page.sections['Sequatchie County']:
        raise ValueError('Sequatchie County directory caveat changed')
    existing = {p.stem for p in OUT.glob('*.json')}
    missing = [(name, slug) for name, slug in counties.items() if slug not in existing]
    if not args.write:
        print(f'Tennessee directory: 95/95 county headings; {len(existing)} existing records; '
              f'{len(missing)} source-directory records to create')
        return
    for name, slug in missing:
        note = ('The state GOP directory identifies a county contact, not a current County '
                'Executive Committee seat allocation or roster. No committee member or '
                'vacancy is inferred from that contact.')
        if name == 'Scott County':
            note = ('The state GOP directory says no Scott County party is established. '
                    'This does not establish a statutory zero-seat allocation; county '
                    'CEC capacity and membership remain unverified.')
        elif name == 'Sequatchie County':
            note = ('The state GOP directory labels the county contact VACANT. That label '
                    'does not establish a vacant CEC seat; allocation and membership '
                    'remain unverified.')
        doc = {
            'county': name, 'checked_at': CHECKED_AT, 'method': 'none_found',
            'as_of': CHECKED_AT,
            'sources': [
                {'url': SOURCE_URL,
                 'title': f'Tennessee Republican Party county GOP directory, {name} entry (checked {CHECKED_AT})',
                 'type': 'source_directory', 'as_of': CHECKED_AT,
                 'sha256': SOURCE_SHA256},
                {'url': RULES_URL,
                 'title': 'Tennessee Republican Party bylaws, Article VIII: county executive committee structure',
                 'type': 'rules', 'as_of': CHECKED_AT},
            ],
            'precincts': [],
            'totals': {'precincts': 0, 'seats': 0, 'filled': 0, 'empty': 0,
                       'empty_no_filer': 0, 'unknown': 0},
            'coverage': 'partial',
            'coverage_note': ('No county-specific approved CEC bylaws, complete seat '
                              'allocation, dated roster, or certified vacancy list was '
                              'verified. Zero listed seats means no verified inventory, '
                              'not zero committee positions.'),
            'notes': note,
        }
        (OUT / f'{slug}.json').write_text(json.dumps(doc, indent=1) + '\n')
    print(f'Tennessee directory: created {len(missing)} partial county records; '
          '95/95 counties now represented')


if __name__ == '__main__':
    main()
