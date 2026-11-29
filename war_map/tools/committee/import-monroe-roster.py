#!/usr/bin/env python3
"""Reconcile a saved Monroe County GOP member page with the official seat inventory.

Download https://www.monroecountygop.com/members to a local HTML file, then run
this script with that path. It checks all 55 precincts and 114 allocated seats
before changing the county JSON. Use --write after reviewing the printed totals.
An undated ``Vacant`` roster label remains unknown, not a verified current vacancy.
"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/monroe.json'
ROSTER_URL = 'https://www.monroecountygop.com/members'
UNIT = re.compile(r'tracking-\[0\.18em\] text-mist">([^<]+)</div><ul[^>]*>(.*?)</ul>')
MEMBER = re.compile(r'<li[^>]*>([^<]+)</li>')
ORDINALS = {'one': '1', 'two': '2', 'three': '3', 'four': '4',
            'five': '5', 'six': '6', 'seven': '7',
            'first': '1', 'second': '2', 'third': '3',
            'fourth': '4', 'fifth': '5', 'sixth': '6',
            'northern': 'north', 'southern': 'south',
            'eastern': 'east', 'western': 'west'}


def normalized_unit(name):
    name = re.sub(r'^\d+(?:-\d+|[nsew])?\s+', '', name.lower())
    words = name.replace(' ward', '').split()
    return ' '.join(ORDINALS.get(word, word) for word in words)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    page = args.html.read_text()
    if 'Term Expires May 2030' not in page:
        raise ValueError('Roster term marker missing; inspect the source')
    units = [(name, MEMBER.findall(members)) for name, members in UNIT.findall(page)]
    county = json.loads(COUNTY.read_text())
    precincts = county['precincts']
    if len(units) != 55 or len(precincts) != 55:
        raise ValueError('Expected 55 Monroe precincts in both sources')
    if sum(len(members) for _, members in units) != 114:
        raise ValueError('Expected 114 published roster positions')
    for (name, members), precinct in zip(units, precincts):
        if normalized_unit(name) != normalized_unit(precinct['name']):
            raise ValueError(f'Precinct order changed: {name} / {precinct["name"]}')
        if len(members) != len(precinct['seats']):
            raise ValueError(f'Seat count differs for {name}')
        for label, seat in zip(members, precinct['seats']):
            if label == 'Vacant':
                # The page has no publication date. Its Vacant labels do not
                # establish a present vacancy; retain stronger election data.
                if seat['status'] == 'filled':
                    raise ValueError(f'Roster conflicts with elected winner: {name}')
                seat.pop('holder', None)
            else:
                seat['status'] = 'filled'
                seat['holder'] = label
    count = {status: sum(s['status'] == status for p in precincts for s in p['seats'])
             for status in ('filled', 'empty', 'empty_no_filer', 'unknown')}
    if count != {'filled': 91, 'empty': 0, 'empty_no_filer': 0, 'unknown': 23}:
        raise ValueError(f'Unexpected roster reconciliation: {count}')
    today = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    county['checked_at'] = today
    county['as_of'] = today
    county['method'] = 'roster'
    county['sources'] = [source for source in county['sources'] if source['url'] != ROSTER_URL]
    county['sources'].append({
        'url': ROSTER_URL,
        'title': 'Monroe County Republican Committee, current precinct member roster (term expires May 2030; page undated)',
        'type': 'roster', 'as_of': today,
    })
    county['totals'].update(count)
    marker = ' Current party roster checked '
    county['notes'] = county['notes'].split(marker)[0] + (marker + today +
        ' lists 91 precinct members across the same 55 precincts and 114 positions. '
        'The page is undated, so its 23 "Vacant" labels remain unknown rather than current verified vacancies. '
        'Party roster names supersede election-result names where a member name or position order differs; '
        'the roster may reflect appointments after the primary.')
    print(json.dumps(count, indent=2))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=2) + '\n')


if __name__ == '__main__':
    main()
