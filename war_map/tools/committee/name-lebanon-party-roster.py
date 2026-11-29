#!/usr/bin/env python3
"""Name Lebanon's already filled seats using its public precinct member roster.

The party page is undated. This importer transcribes only precinct rows whose
listed members reconcile with the county record's filled seats. Election winner
statuses remain unchanged; conflicting Lebanon 4th Ward is deliberately omitted.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/lebanon.json'
URL = 'https://www.lebanoncountygop.org/lcrc-members-by-laws/'
CHECKED = '2026-11-28'

# Precinct names in the county file; member names follow the party's webpage.
# These rows were reconciled against already named election winners manually.
ROSTER = {
    'Lebanon 3rd Ward': ('Jessica L. Fox', 'Ryan J. Fraytic'),
    'Lebanon 5th Ward East': ('Ian Firestine', 'Robert Firestine', 'Frank A. Nye'),
    'Lebanon 5th Ward Middle': ('Tyler B. Duvall', 'Angelina Marko', 'George Shaak, Jr.'),
    'Lebanon 7th Ward': ('Scott Roush', 'Edward Matthews', 'Michael R. Ceresini'),
    'Lebanon 9th Ward': ('Charles Lichtman', 'Jon Shuey', 'Paul H. Sweinhart'),
    'Cornwall South': ('Arthur Carpenter', 'Bryan Pilkington'),
    'Myerstown North': ('Corey Leedom', 'Ronda L. Lucas'),
    'Palmyra East': ('Denver Wilson', 'Shawn Witmer'),
    'Palmyra West': ('Aaron Bechtel', 'John Brettler', 'Brian Craig'),
    'Richland': ('Kelly Bricker', 'Stephen Kiefer', 'Shirley Landes'),
    'Bethel Mount Zion': ('Dorinda Blatt', 'Wesley Harding', 'Russell S. Wolfe, Jr.'),
    'Jackson East': ('Joe Gresh', 'Thomas B. Morrissey', 'Barb Seifert'),
    'North Annville': ('Cindy Eby', 'Doug Eby', 'Charles Greenawalt'),
    'North Londonderry North': ('Amanda Felker', 'Jake Felker', 'Christopher C. Kimmell'),
    'North Londonderry West': ('Jessica Mintonye', 'Nate Tulli', 'Seth Steinmetz'),
    'West Cornwall': ('Rodney “Rick” Heisey', 'Jeffery D. Steckbeck', 'Dennis Tulli'),
    'West Lebanon': ('Luann Horn', 'Paul Matters, Jr.', 'Sally Ann Templin'),
}

# Existing 2024 election winner spelling is kept; these are the roster names
# corresponding to those already named slots. Every other name fills an unnamed
# generic seat. This avoids overwriting any election-result evidence.
MATCHED = {
    'Lebanon 5th Ward Middle': ('Tyler B. Duvall', 'Angelina Marko'),
    'Lebanon 7th Ward': ('Scott Roush', 'Edward Matthews'),
    'Lebanon 9th Ward': ('Jon Shuey',),
    'Cornwall South': ('Arthur Carpenter',),
    'Myerstown North': ('Corey Leedom',),
    'Palmyra West': ('Brian Craig',),
    'Richland': ('Kelly Bricker', 'Stephen Kiefer'),
    'Bethel Mount Zion': ('Dorinda Blatt', 'Russell S. Wolfe, Jr.'),
    'North Annville': ('Charles Greenawalt',),
    'North Londonderry North': ('Jake Felker',),
    'North Londonderry West': ('Jessica Mintonye', 'Nate Tulli'),
    'West Cornwall': ('Rodney “Rick” Heisey', 'Jeffery D. Steckbeck'),
    'West Lebanon': ('Paul Matters, Jr.',),
}


def normalize(name):
    import re
    name = name.upper().replace('“', '').replace('”', '')
    name = re.sub(r'\b(BUD|RICK)\b', '', name)
    name = re.sub(r'\b(JR|SR|II|III)\b', '', name)
    name = re.sub(r'[^A-Z ]', ' ', name)
    words = name.split()
    # Middle names/initials do not affect unambiguous first-last matches.
    if not words:
        return ('', '')
    first = {'ED': 'EDWARD', 'JEFFERY': 'JEFFREY'}.get(words[0], words[0])
    last = words[-1]
    return first, last


def update(doc):
    if doc['county'] != 'Lebanon' or doc['totals']['seats'] != 180:
        raise ValueError('Lebanon county base evidence changed')
    source = next((s for s in doc['sources'] if s['url'] == URL and s['type'] == 'roster'), None)
    if not source or source['as_of'] != CHECKED:
        raise ValueError('Lebanon party roster source missing')
    precincts = {p['name']: p for p in doc['precincts']}
    named = 0
    for unit, names in ROSTER.items():
        if unit not in precincts:
            raise ValueError(f'{unit}: missing county precinct')
        seats = precincts[unit]['seats']
        filled = [s for s in seats if s['status'] == 'filled']
        if len(filled) != len(names) or len(set(names)) != len(names):
            raise ValueError(f'{unit}: roster and filled-seat counts differ')
        existing = [s for s in filled if s.get('holder') and s.get('source_url') != URL]
        expected = MATCHED.get(unit, ())
        if len(existing) != len(expected) or {normalize(s['holder']) for s in existing} != {normalize(n) for n in expected}:
            raise ValueError(f'{unit}: existing winners do not match roster')
        if len({normalize(n) for n in names}) != len(names):
            raise ValueError(f'{unit}: ambiguous roster names')
        new_names = [n for n in names if normalize(n) not in {normalize(m) for m in expected}]
        targets = [s for s in filled if s not in existing]
        if len(new_names) != len(targets):
            raise ValueError(f'{unit}: unnamed seat mismatch')
        for seat, name in zip(targets, new_names):
            if seat.get('holder') not in (None, name):
                raise ValueError(f'{unit}: roster name changed')
            if not seat.get('holder'):
                named += 1
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    sentence = (' Additional filled seats are named from the undated public party '
                'roster checked November 28, 2026, only where precinct counts and '
                'existing election winner names reconcile. The website does not give '
                'an update date; it does not establish when a person joined or left.')
    if sentence not in doc['notes']:
        doc['notes'] += sentence
    return doc, named


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc, named = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print(f'Lebanon: {named} previously unnamed filled seats matched to party roster')


if __name__ == '__main__':
    main()
