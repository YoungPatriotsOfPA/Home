#!/usr/bin/env python3
"""Apply visually transcribed names from Blair GOP's 2025 committee list.

Download the PDF at ROSTER_URL, then run this script with its local path. The
hash protects the reviewed five-page scan from silent replacement. Blank rows
are deliberately left unknown; this list does not certify vacancies.
"""

import hashlib
import json
import sys
from pathlib import Path

ROSTER_URL = 'https://www.blaircogop.com/_files/ugd/bade8e_d77f2eb32bd745fc99474ea83045f15a.pdf'
ROSTER_SHA256 = 'c7ed6b3a6591f1d984eac596bdd43b702a762fe370bf4e0cc17d09c2fb9d8631'
CHECKED_AT = '2026-11-28'
COUNTY = Path(__file__).resolve().parents[2] / 'committee' / 'blair.json'

# Only names occupying seats that the election-only file left unknown. These
# were checked against the rendered scan, not inferred from its empty rows.
ADDITIONS = {
    'Altoona Ward 2, Precinct 2': ['Christopher Bearer', 'Crystal Bearer'],
    'Altoona Ward 5, Precinct 3': ['Taylor Carini', 'Michael Haire'],
    'Altoona Ward 6, Precinct 2': ['Stephen Port'],
    'Altoona Ward 10, Precinct 1': ['Charles Gillespie', 'Dave Ellis'],
    'Altoona Ward 11, Precinct 1': ['Linda Neugebauer', 'William Neugebauer'],
    'Altoona Ward 12, Precinct 4': ['Matt Zupon'],
    'Altoona Ward 13, Precinct 1': ['Tammy Woleslagle'],
    'Altoona Ward 13, Precinct 2': ['Erik Cagle'],
    'Altoona Ward 14, Precinct 2': ['Sue Sidney'],
    'Altoona Ward 14, Precinct 3': ['Mark Stephens'],
    'Antis Township, District 1': ['Jake Bollinger', 'CJ Caracciolo'],
    'Frankstown Twp, District 2': ['Robert Hess'],
    'Hollidaysburg Boro, Ward 1': ['Dwain Key'],
    'Hollidaysburg Boro, Ward 2': ['Sean Woleslagle'],
    'Hollidaysburg Boro, Ward 4': ['Dawn Harpster'],
    'Hollidaysburg Boro, Ward 6': ['Joel Seelye', 'Damian Williams'],
    'Huston Township': ['Denise Stayer'],
    'Logan Twp, District 6': ['Devin Spradling'],
    'Taylor Twp': ['William Wigman'],
    'Tyrone Boro, Ward 4': ['Chris Harpster'],
    'Williamsburg Borough': ['Karissa Nevitt'],
}


def main(pdf_path: Path) -> None:
    digest = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    if digest != ROSTER_SHA256:
        raise ValueError(f'Blair roster PDF SHA-256 changed: {digest}')
    county = json.loads(COUNTY.read_text())
    precincts = {p['name']: p for p in county['precincts']}
    added = 0
    for place, names in ADDITIONS.items():
        seats = precincts[place]['seats']
        known = {s.get('holder') for s in seats}
        for name in names:
            if name in known:
                continue
            seat = next((s for s in seats if s['status'] == 'unknown'), None)
            if seat is None:
                raise ValueError(f'No unknown seat remains in {place} for {name}')
            seat.update(status='filled', holder=name, source_url=ROSTER_URL,
                        source_checked_at=CHECKED_AT)
            added += 1
    county['checked_at'] = CHECKED_AT
    if not any(s['url'] == ROSTER_URL for s in county['sources']):
        county['sources'].append({
            'url': ROSTER_URL,
            'title': 'Blair County Republican Committee 2025 Committee List; five-page party roster (PDF created November 17, 2025)',
            'type': 'roster',
            'as_of': '2025-11-17',
            'sha256': ROSTER_SHA256,
        })
    note = (' The county party\'s 2025 Committee List, created November 17, 2025, '
            'adds 27 named occupants to election-unresolved seats. Blank rows are '
            'not treated as vacancies. These roster occupants are evidence as of '
            'the roster date; later departures and appointments are unverified.')
    county['notes'] = county['notes'].replace(
        'Vacancies filled by appointment after May 2025 are not captured.',
        'Appointments after the election are captured only where the November 2025 party roster names an occupant.')
    county['notes'] = county['notes'].replace(
        'Holder names come from the official results export: on each seat already counted as filled, the winning ballot candidate as printed (named write-ins are never used).',
        'Election-result holder names are the winning ballot candidates as printed; 27 additional occupant names come from the November 2025 party roster.')
    county['notes'] = county['notes'].replace('adds 26 named occupants', 'adds 27 named occupants')
    if note not in county['notes']:
        county['notes'] += note
    totals = county['totals']
    totals['filled'] = sum(s['status'] == 'filled' for p in county['precincts'] for s in p['seats'])
    totals['unknown'] = sum(s['status'] == 'unknown' for p in county['precincts'] for s in p['seats'])
    assert totals['seats'] == sum(totals[k] for k in ('filled', 'empty', 'empty_no_filer', 'unknown'))
    COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    print(f'Blair: {added} newly named seats, {totals["filled"]} filled, {totals["unknown"]} unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(f'Usage: {Path(sys.argv[0]).name} PARTY_ROSTER.pdf')
    main(Path(sys.argv[1]))
