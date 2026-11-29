#!/usr/bin/env python3
"""Verify Fulton GOP's three-member allocation for each of 13 municipalities.

Download https://fultonpagop.com/ and pass its saved HTML path. The party
publishes capacity and appointment eligibility, but not a member roster.
"""

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/fulton.json'
MUNICIPALITIES = (
    'Ayr', 'Belfast', 'Bethel', 'Brush Creek', 'Dublin', 'Licking Creek',
    'Mc Connellsburg', 'Taylor', 'Thompson', 'Todd', 'Union', 'Valley-Hi', 'Wells',
)


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('party_html', type=Path)
    args = parser.parse_args()
    visible = VisibleText()
    visible.feed(args.party_html.read_text())
    text = re.sub(r'\s+', ' ', ' '.join(visible.parts)).lower()
    if 'each municipality is represented by three commitee members' not in text:
        raise ValueError('The party no longer states three committee members per municipality')
    if 'registered republicans in fulton county may be appointed' not in text:
        raise ValueError('The party appointment statement changed')
    section = text.split('municipalities', 1)[1].split('there are committee positions available', 1)[0]
    for name in MUNICIPALITIES:
        source_name = name.replace('Mc Connellsburg', 'McConnellsburg').lower()
        suffix = 'borough' if name in ('Mc Connellsburg', 'Valley-Hi') else 'township'
        if not re.search(r'\b' + re.escape(source_name) + r' ' + suffix + r'\b', section):
            raise ValueError(f'Municipality missing from party source: {name}')

    county = json.loads(COUNTY.read_text())
    if county['method'] != 'seat_allocation' or county['seats_per_precinct'] != 3:
        raise ValueError('Fulton allocation metadata differs from party source')
    if [p['name'] for p in county['precincts']] != list(MUNICIPALITIES):
        raise ValueError('Fulton municipality inventory differs from party source')
    if county['totals'] != {'precincts': 13, 'seats': 39, 'filled': 0,
                            'empty': 0, 'empty_no_filer': 0, 'unknown': 39}:
        raise ValueError('Fulton totals differ from party source')
    for row in county['precincts']:
        if len(row['seats']) != 3 or any(s['status'] != 'unknown' for s in row['seats']):
            raise ValueError(f"Unverified occupancy or capacity: {row['name']}")
    print('Fulton verified: 13 municipalities, 39 authorized seats; occupancy unknown')


if __name__ == '__main__':
    main()
