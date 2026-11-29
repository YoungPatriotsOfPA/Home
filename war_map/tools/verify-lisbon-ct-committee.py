#!/usr/bin/env python3
"""Verify Lisbon's municipal Republican town committee roster.

Save https://www.lisbonct.gov/208/Lisbon-Republican-Town-Committee,
then run this script with the saved HTML. Add --write to update the partial
Southeastern Connecticut record after reviewing a changed page and hash.
"""

import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COUNTY = ROOT / 'states/ct/committee/southeastern-connecticut-planning-region.json'
URL = 'https://www.lisbonct.gov/208/Lisbon-Republican-Town-Committee'
SHA256 = '6d38656f593affacef160a9d1b7854cdbc1820a4f01dd3bc56229505db672196'
CHECKED = '2026-11-28'
MEMBERS = (
    'Susan Hull', 'Toni Violette', 'Brandi Larkin', 'Karen Barber',
    'Thomas W. Sparkman', 'Robert T. Browne Sr.', 'Randall Baah',
    'Betsy M. Barrett', 'Nicolas Biancarosa', 'Michele Chamberlain',
    'Michael Costanza', 'Benjamin E. Hull III', 'Daryl Lafiera',
    'Kevin Larkin', 'Michael Lutzen', 'Veronica Lutzen',
    'Leo A. MacDonald', 'David Poole', 'Dennis Savage', 'Larry Sposato',
    'Katie Vane', 'Leo Waterman', 'Patricia Waterman',
)


class Roster(HTMLParser):
    def __init__(self):
        super().__init__()
        self.heading = False
        self.members = False
        self.item = False
        self.text = ''
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == 'h2':
            self.heading = True
            self.text = ''
        elif tag == 'li' and self.members:
            self.item = True
            self.text = ''

    def handle_data(self, text):
        if self.heading or self.item:
            self.text += text

    def handle_endtag(self, tag):
        if tag == 'h2' and self.heading:
            self.members = self.text.strip() == 'Members'
            self.heading = False
            self.text = ''
        elif tag == 'li' and self.item:
            self.rows.append(' '.join(self.text.split()))
            self.item = False
            self.text = ''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    raw = args.html.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError('Lisbon municipal roster changed; review the page before updating')
    roster = Roster()
    roster.feed(raw.decode('utf-8'))
    names = [row.rsplit(',', 1)[0] for row in roster.rows]
    if len(names) != 26 or set(names) != set(MEMBERS) | {'Robert Browne'}:
        raise ValueError('Lisbon roster rows changed')
    if names.count('Karen Barber') != 2 or names.count('Brandi Larkin') != 2:
        raise ValueError('Expected duplicate officer/member rows changed')
    # The page may refer to Robert Browne and Robert T. Browne Sr. as the
    # same person; count only the longer entry until identity is resolved.
    assert len(MEMBERS) == 23
    doc = json.loads(COUNTY.read_text())
    if doc['county'] != 'Southeastern Connecticut Planning Region':
        raise ValueError('Unexpected CT region')
    group = {'name': 'Lisbon Republican Town Committee', 'seats': [
        {'seat': f'Listed member {i}', 'status': 'filled'} for i in range(1, 24)
    ]}
    other = [p for p in doc['precincts'] if p['name'] != group['name']]
    if len(other) != 1 or other[0]['name'] != 'Preston Republican Town Committee':
        raise ValueError('Expected Preston roster group missing')
    doc['precincts'] = other + [group]
    doc['totals'] = {'precincts': 2, 'seats': 40, 'filled': 40,
                     'empty': 0, 'empty_no_filer': 0, 'unknown': 0}
    doc['sources'] = [s for s in doc['sources'] if s['url'] != URL]
    doc['sources'].append({'url': URL,
        'title': 'Town of Lisbon Republican Town Committee public member list; 23 conservatively distinct people',
        'type': 'roster', 'as_of': CHECKED, 'sha256': SHA256})
    doc['coverage_note'] = ('The Preston municipal page lists 17 members, and Lisbon lists at least 23 '
                            'distinct members. Neither page establishes its authorized seat count or '
                            'vacancies. Other Southeastern Connecticut committees are not enumerated.')
    doc['notes'] = ('The live municipal rosters were checked November 28, 2026. Lisbon lists 26 rows: '
                    'Karen Barber and Brandi Larkin each appear twice, and Robert Browne may be the '
                    'same person as Robert T. Browne Sr. Only 23 conservatively distinct Lisbon people '
                    'are counted. The page is undated, so it does not prove current authorized capacity '
                    'or any vacancy; no names are stored in the public seat array.')
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    elif json.loads(COUNTY.read_text()) != doc:
        raise ValueError('Stored Southeastern CT record differs from checked Lisbon roster')
    print('Lisbon: 26 published rows, at least 23 distinct members; capacity and vacancies unknown')


if __name__ == '__main__':
    main()
