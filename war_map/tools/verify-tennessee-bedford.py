#!/usr/bin/env python3
"""Check Bedford's five CEC officer roles against saved GOP pages.

Usage: python3 war_map/tools/verify-tennessee-bedford.py about.html directory.html
The About Us page is undated, so the eight roles are partial coverage only.
"""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
COUNTY = ROOT / 'states/tn/committee/bedford-county.json'
ABOUT_SHA = 'd935bee86dfd0188d46231b2e1be7c2f218307109164b76ad283971b355a8696'
DIRECTORY_SHA = 'b58b5a980f9915214b87d4ec5473f40fa0e238ee74a9abb4af350d5459e401b1'
EXPECTED = {
    'Maleah Claxton, Chairman': 'Chair',
    'Chris White, Vice Chairman': 'Vice Chair',
    'Michelle Conkey-Sajban, Secretary': 'Secretary',
    'Shanna Boyette, Treasurer': 'Treasurer',
    'Chad Fletcher, Vice Treasurer': 'Vice Treasurer',
    'Drew Reed, Member At Large': 'Member at large 1',
    'Scott Johnson, Member At Large': 'Member at large 2',
    'Danny Robbins, Member At Large': 'Member at large 3',
}


class Headings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_heading = False
        self.text = ''
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == 'h3':
            self.in_heading = True
            self.text = ''

    def handle_data(self, data):
        if self.in_heading:
            self.text += data

    def handle_endtag(self, tag):
        if tag == 'h3' and self.in_heading:
            self.rows.append(self.text.strip())
            self.in_heading = False


def saved(path, digest):
    blob = Path(path).read_bytes()
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError(f'{path}: source checksum changed')
    return blob.decode('utf-8')


def main(about_path, directory_path):
    about = Headings()
    about.feed(saved(about_path, ABOUT_SHA))
    roles = {row for row in about.rows if row in EXPECTED}
    if roles != set(EXPECTED):
        raise ValueError(f'Bedford leadership roster differs: {sorted(set(EXPECTED) - roles)}')
    directory = saved(directory_path, DIRECTORY_SHA)
    section = directory.split('>Bedford County<', 1)[1].split('>Benton County<', 1)[0]
    if 'Maleah Claxton' not in section:
        raise ValueError('Current state directory does not corroborate Bedford chair listing')
    doc = json.loads(COUNTY.read_text())
    seats = doc['precincts'][0]['seats']
    officer_names = [row.split(', ', 1)[0] for row in list(EXPECTED)[:5]]
    expected_seats = [
        {'seat': role, 'status': 'filled', 'holder': name,
         'source_url': doc['sources'][1]['url'], 'source_checked_at': doc['checked_at']}
        for role, name in zip(list(EXPECTED.values())[:5], officer_names)
    ]
    if doc['method'] != 'roster' or doc['coverage'] != 'partial' or \
       seats != expected_seats or \
       doc['totals'] != {'precincts': 1, 'seats': 5, 'filled': 5,
                         'empty': 0, 'empty_no_filer': 0, 'unknown': 0}:
        raise ValueError('Stored Bedford roles do not match the verified partial roster')
    print('Bedford: five named CEC officers verified; three at-large roles excluded; full CEC capacity unverified')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: verify-tennessee-bedford.py about.html directory.html')
    main(sys.argv[1], sys.argv[2])
