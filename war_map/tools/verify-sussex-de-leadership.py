#!/usr/bin/env python3
"""Verify the Sussex GOP's named board and district leadership roles.

Save https://www.sussex.gop/about-sussex-gop as HTML and pass its path. The
undated party page does not identify the 236 election-district committeepersons.
"""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / 'states/de/committee/sussex-county.json'
URL = 'https://www.sussex.gop/about-sussex-gop'
SHA = 'cea8aba02ff6142acc1bd358696ae3eaf920053be588716fb13c364e72547a42'
CHECKED = '2026-11-28'
ROLES = {
    'Sussex GOP Executive Board': {'Chair': 'Tom Molnar', 'Vice Chair': 'Sheppard Kilby',
                                   'Secretary': 'Pat Sigler', 'Treasurer': 'Leeann Wells'},
    'Representative District 4': {'Chair': 'Hal Godwin', 'Vice Chair': 'Jody Trinsey'},
    'Representative District 14': {'Chair': None, 'Vice Chair': None},
    'Representative District 20': {'Chair': 'Tracie Caronia', 'Vice Chair': 'Ira Hurwitz'},
    'Representative District 35': {'Chair': None, 'Vice Chair': 'Lewis Briggs'},
    'Representative District 36': {'Chair': 'Albert "Bert" Adams', 'Vice Chair': None},
    'Representative District 37': {'Chair': 'Annie Richardson', 'Vice Chair': None},
    'Representative District 38': {'Chair': None, 'Vice Chair': None},
    'Representative District 39': {'Chair': 'Charles Michel', 'Vice Chair': 'Roy Collins'},
    'Representative District 40': {'Chair': 'Marci Scott', 'Vice Chair': 'Hope Whaley'},
    'Representative District 41': {'Chair': 'Ernie Roy', 'Vice Chair': None},
}


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


def main():
    if len(sys.argv) != 2:
        raise SystemExit('Usage: verify-sussex-de-leadership.py SAVED-PARTY-PAGE.html')
    raw = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('Sussex party page changed; review current roles before updating')
    parser = VisibleText()
    parser.feed(raw.decode())
    text = ' '.join(parser.parts)
    sections = text.split('SUSSEX COUNTY REPUBLICAN COMMITTEE EXECUTIVE BOARD', 1)[1]
    board, districts = sections.split('SUSSEX COUNTY REPUBLICAN DISTRICTS & LEADERSHIP', 1)
    for role, name in ROLES['Sussex GOP Executive Board'].items():
        if f'{name} {role}' not in board:
            raise ValueError(f'Executive {role} differs from reviewed page')
    district_labels = list(ROLES)[1:]
    for index, label in enumerate(district_labels):
        number = label.split()[-1]
        heading = ('41st' if number == '41' else '4th' if number == '4' else
                   '14th' if number == '14' else '20th' if number == '20' else
                   '35th' if number == '35' else '36th' if number == '36' else
                   '37th' if number == '37' else '38th' if number == '38' else
                   '39th' if number == '39' else '40th') + ' District'
        section = districts.split(heading, 1)[1]
        if index + 1 < len(district_labels):
            next_number = district_labels[index + 1].split()[-1]
            next_heading = next_number + ('st' if next_number == '41' else 'th') + ' District'
            section = section.split(next_heading, 1)[0]
        for role, name in ROLES[label].items():
            prefix = 'RDC' if role == 'Chair' else 'VRDC'
            if label == 'Representative District 41' and role == 'Chair':
                prefix = 'R DC'
            if f'{prefix} {name or "Vacant"}' not in section:
                raise ValueError(f'{label} {role} differs from reviewed page')

    county = json.loads(RECORD.read_text())
    source = next(s for s in county['sources'] if s['url'] == URL)
    if source.get('sha256') != SHA or county['checked_at'] != CHECKED:
        raise ValueError('County source or checked date differs')
    precincts = {p['name']: p for p in county['precincts']}
    for precinct, roles in ROLES.items():
        seats = {s['seat']: s for s in precincts[precinct]['seats']}
        for role, name in roles.items():
            seat = seats[role]
            if name is None:
                if seat['status'] != 'unknown' or 'holder' in seat:
                    raise ValueError(f'{precinct} {role}: undated Vacant label cannot prove current occupancy')
            elif seat != {'seat': role, 'status': 'filled', 'holder': name,
                          'source_url': URL, 'source_checked_at': CHECKED}:
                raise ValueError(f'{precinct} {role}: stored holder differs')
    print('Sussex: 16 named leaders; eight undated Vacant labels kept unknown; EDC occupancy unknown')


if __name__ == '__main__':
    main()
