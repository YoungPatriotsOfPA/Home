#!/usr/bin/env python3
"""Verify Sussex GOP's four executive-board offices against a saved party page.

Save https://www.sussex.gop/about-sussex-gop, then run this script with that
HTML file. Add --write after reviewing the four offices. Election-district
committeeperson occupancy remains unknown.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/de/committee/sussex-county.json'
URL = 'https://www.sussex.gop/about-sussex-gop'
SHA256 = 'cea8aba02ff6142acc1bd358696ae3eaf920053be588716fb13c364e72547a42'
START = 'SUSSEX COUNTY REPUBLICAN COMMITTEE EXECUTIVE BOARD'
END = 'SUSSEX COUNTY REPUBLICAN DISTRICTS & LEADERSHIP'
LEADERS = [('Tom Molnar', 'Chair'), ('Sheppard Kilby', 'Vice Chair'),
           ('Pat Sigler', 'Secretary'), ('Leeann Wells', 'Treasurer')]


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        if data.strip():
            self.parts.append(data.strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    raw = args.snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError('Sussex GOP page changed; review the current board before refreshing')
    parsed = Text()
    parsed.feed(raw.decode())
    words = parsed.parts
    section = words[words.index(START) + 1:words.index(END)]
    if section != [part for pair in LEADERS for part in pair]:
        raise ValueError(f'Executive-board roster changed: {section}')
    doc = json.loads(COUNTY.read_text())
    board = {'name': 'Sussex GOP Executive Board', 'seats': [
        {'seat': role, 'status': 'filled'} for _, role in LEADERS]}
    original = doc['precincts']
    has_board = original and original[0]['name'] == board['name']
    district_rows = original[1:] if has_board else original
    if len(district_rows) != 128 or sum(len(p['seats']) for p in district_rows) != 256:
        raise ValueError('Sussex district inventory changed; reconcile it before updating board')
    if has_board and original[0] != board:
        raise ValueError('Stored executive board differs from checked page')
    rows = [board, *district_rows]
    total = {'precincts': 129, 'seats': 260, 'filled': 16, 'empty': 8,
             'empty_no_filer': 0, 'unknown': 236}
    if not args.write:
        if doc['precincts'] != rows or doc['totals'] != total:
            raise ValueError('Stored Sussex board differs from source-checked inventory')
        print('Sussex GOP: four executive-board offices verified filled; 236 EDC statuses unknown')
        return
    doc['precincts'] = rows
    doc['totals'] = total
    doc['sources'] = [s for s in doc['sources'] if s.get('url') != URL]
    doc['sources'].append({
        'url': URL,
        'title': 'Sussex GOP team page, executive board and district leadership; four board offices named',
        'type': 'roster', 'as_of': '2026-11-28', 'sha256': SHA256,
    })
    doc['coverage_note'] = ('The party lists two committeeperson positions per election district, '
        'and the state lists 118 ordinary Sussex election districts: 236 EDC positions with '
        'occupancy unknown. Two footnoted special entries remain unverified. Ten district chairs '
        'and ten vice chairs are separately sourced (12 filled, eight labeled Vacant at the party '
        'page check date). The four named executive-board offices are also filled at the check '
        'date. Roles may overlap in people; this is not a distinct-member count or a complete '
        'current county vacancy count.')
    doc['notes'] = ('The state election-district table is dated February 13, 2024 and states it is '
        'in use through the 2030 general election. The Sussex GOP describes two Election District '
        'Committeepersons per ED. No published 2026 EDC roster or selection result was found, so '
        'all 236 ordinary EDC position statuses are unknown. The separately listed RDC/VRDC and '
        'executive-board statuses come from the Sussex GOP page checked November 28, 2026. '
        'Party leadership and EDC positions may be held by the same people.')
    COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Wrote Sussex GOP: four executive-board offices filled; 236 EDC statuses unknown')


if __name__ == '__main__':
    main()
