#!/usr/bin/env python3
"""Apply Belmont's signed December 2025 Republican town committee filing.

The town-clerk-hosted CPF 101 WTC membership update lists 35 distinct regular
officers and members, exactly Belmont's authorized 2024 committee capacity.
Two associate members are excluded. Names were checked against the rendered
three-page scan; the SHA-256 pins that edition for a repeatable refresh.
"""

import hashlib
import json
import sys
from pathlib import Path


SOURCE_URL = 'https://belmont-ma.gov/DocumentCenter/View/12536/Republican-Town-Committee---2025-Membership-Update-PDF'
SOURCE_SHA256 = '86539ce447999ece3c27b42824e1e4d66e61ea9823d2335390617dbac719c468'
CHECKED_AT = '2026-11-28'
COUNTY = Path(__file__).resolve().parents[1] / 'states' / 'ma' / 'committee' / 'middlesex-county.json'
NAMES = [
    'Tommasina Anne Olson', 'Carmela Picone', 'Janice M. Ellard',
    'John T. Umina', 'MaryEllen Oberhauser', 'Catherine A. Umina',
    'Brenda L. Dzierzeski', 'Guy A. Carbone', 'John I. Olson',
    'William P. Dunham Jr.', 'Elizabeth Mary Molle', 'Peter A. Mancini',
    'Antonio Robert Molle', 'Chris Molle', 'David Emello',
    'Paul L. Minor', 'Len Abram', 'Richard H. Rosen', 'Laurie Carlson',
    'Mary A. Zammitti', 'Deran Muckjian', 'Joanne Papalia', 'Roy Paplia',
    'Ivan Cai', 'Dolores Maykis', 'Christopher R. Howe',
    'Raymond J. Johnson', 'Liz Allison', 'Diana Prach', 'Jin Xu',
    'Lisa Pargoli', 'Suzanne Bloore', 'Adam Malinowski',
    'J. Patrick Leahy', 'Margaret Callanan',
]


def main(pdf_path: Path) -> None:
    actual = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    if actual != SOURCE_SHA256:
        raise ValueError(f'Belmont PDF checksum changed: {actual}')
    county = json.loads(COUNTY.read_text())
    unit = next(p for p in county['precincts'] if p['name'] == 'Belmont Republican Town Committee')
    seats = unit['seats']
    assert len(seats) == len(NAMES) == len(set(NAMES)) == 35
    assert all(seat['status'] in ('filled', 'unknown') for seat in seats)
    for seat, name in zip(seats, NAMES):
        seat.update(status='filled', holder=name, source_url=SOURCE_URL,
                    source_checked_at=CHECKED_AT)
    if not any(source['url'] == SOURCE_URL for source in county['sources']):
        county['sources'].append({
            'url': SOURCE_URL,
            'title': 'Belmont Republican Town Committee signed CPF 101 WTC membership update, dated December 26, 2025; 35 regular officers/members and two excluded associate members',
            'type': 'roster',
            'as_of': '2025-12-26',
            'sha256': SOURCE_SHA256,
        })
    note = (' Belmont town-clerk-hosted signed December 26, 2025 membership '
            'filing lists 35 distinct regular officers and members, matching '
            'the authorized capacity; two associate members are excluded. '
            'This supersedes the older 2024 ballot-winner count for Belmont. '
            'Membership after the filing date remains unverified.')
    if note not in county['notes']:
        county['notes'] += note
    county['checked_at'] = CHECKED_AT
    county['totals']['filled'] = sum(s['status'] == 'filled' for p in county['precincts'] for s in p['seats'])
    county['totals']['unknown'] = sum(s['status'] == 'unknown' for p in county['precincts'] for s in p['seats'])
    assert county['totals']['seats'] == sum(county['totals'][key] for key in ('filled', 'empty', 'empty_no_filer', 'unknown'))
    COUNTY.write_text(json.dumps(county, indent=1, ensure_ascii=True) + '\n')
    print('Belmont: 35 named filled seats in 2025 filing; Middlesex totals', county['totals'])


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(f'Usage: {Path(sys.argv[0]).name} BELMONT_2025_FILING.pdf')
    main(Path(sys.argv[1]))
