#!/usr/bin/env python3
"""Attach names from two reviewed municipal Republican committee rosters.

This does not infer vacancies or alter occupancy counts. Recheck the pages
before rerunning for a later publication date; both may change.
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / 'states' / 'ma' / 'committee'
CHECKED_AT = '2026-11-28'
ROSTERS = (
    (
        'hampden-county.json',
        'Wilbraham Republican Town Committee',
        'https://www.wilbraham-ma.gov/310/Republican-Town-Committee',
        [
            'John P. McGrath', 'Brenden Hammerle', 'Mary McGrath',
            'Elfriede Kenney', 'Edith Julie Baker', 'Christina Beckel',
            'William Bontempi', 'James Burke', 'Michael Dane',
            'Jeff Farnsworth', 'Tracey Farnsworth', 'Theresa Goodrich',
            'George Gordon', 'Richard Howell', 'James Jurgens',
            'Kathy Krawczyk', 'Lawrence LaBarbera', 'Joseph Lawless',
            'Peter Manolakis', 'Deborah Reavey', 'Thomas Reavey',
            'George Reich', 'James Rooney', 'David Sanders',
            'Marcie Sanders', 'Aaron Shepard', 'Robert Sullivan',
        ],
    ),
    (
        'bristol-county.json',
        'Freetown Republican Town Committee',
        'https://freetownma.gov/1290/Town-Committees',
        ['Kayla Churchill', 'Victoria Hammond', 'Melanie King'],
    ),
)


def main():
    for filename, unit, url, names in ROSTERS:
        path = ROOT / filename
        county = json.loads(path.read_text())
        assert any(source['url'] == url for source in county['sources'])
        precinct = next(p for p in county['precincts'] if p['name'] == unit)
        filled = [seat for seat in precinct['seats'] if seat['status'] == 'filled']
        assert len(filled) == len(names), (unit, len(filled), len(names))
        assert len(set(names)) == len(names)
        for seat, name in zip(filled, names):
            if seat.get('holder') not in (None, name):
                raise ValueError(f'{unit}: conflicting holder in {seat["seat"]}')
            seat['holder'] = name
            seat['source_url'] = url
            seat['source_checked_at'] = CHECKED_AT
        note = (
            f' The {unit} source names all {len(names)} counted members; '
            f'names checked {CHECKED_AT}. Unlisted authorized positions remain unknown.'
        )
        if note not in county['notes']:
            county['notes'] += note
        county['checked_at'] = CHECKED_AT
        path.write_text(json.dumps(county, indent=1, ensure_ascii=True) + '\n')
        print(f'{unit}: named {len(names)} previously counted filled seats')


if __name__ == '__main__':
    main()
