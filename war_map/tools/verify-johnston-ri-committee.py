#!/usr/bin/env python3
"""Check Johnston RI committee capacity against official § 17-12-6.1.

Usage: python3 -I war_map/tools/verify-johnston-ri-committee.py saved-statute.html
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://webserver.rilegislature.gov/Statutes/TITLE17/17-12/17-12-6.1.htm'
SHA = '8f8bf5aba51b82c410636b54d23f1b1ba6e172d697c439f19b6a62935a9a1c73'


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('statute', type=Path)
    args = parser.parse_args()
    assert hashlib.sha256(args.statute.read_bytes()).hexdigest() == SHA, 'Official statute snapshot changed'
    html = Text()
    html.feed(args.statute.read_text())
    text = re.sub(r'\s+', ' ', ' '.join(html.parts)).lower()
    assert 'johnston shall consist of twenty-five (25) members' in text
    assert 'five (5) each to be elected' in text
    assert 'five (5) council districts' in text
    data = json.loads((ROOT / 'states/ri/committee/providence-county.json').read_text())
    assert any(src['url'] == URL and src.get('sha256') == SHA for src in data['sources'])
    districts = [row for row in data['precincts'] if row['name'].startswith('Johnston Council District ')]
    assert {row['name'] for row in districts} == {f'Johnston Council District {n}' for n in range(1, 6)}
    assert all(len(row['seats']) == 5 and all(seat['status'] == 'unknown' for seat in row['seats']) for row in districts)
    assert data['totals'] == {'precincts': 6, 'seats': 26, 'filled': 1, 'empty': 0, 'empty_no_filer': 0, 'unknown': 25}
    assert data['coverage'] == 'partial'
    print('Johnston RI: five districts × five seats = 25 authorized; occupancy unknown')


if __name__ == '__main__':
    main()
