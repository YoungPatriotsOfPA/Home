#!/usr/bin/env python3
"""Apply Wakefield's December 2025 Republican committee membership filing.

The town-clerk-hosted 2026 campaign-finance archive contains a signed CPF 101
WTC dated December 30, 2025. It lists 16 regular members. Three associate
members are excluded. One regular member's handwritten surname is not legible
enough to publish, so that filled seat has no holder name.
"""

import hashlib
import json
import sys
from pathlib import Path


SOURCE_URL = 'https://www.wakefieldma.gov/Archive/ViewFile/Item/219'
SOURCE_SHA256 = 'b279cd14d92ddfee898298c49a64521bf23b19c367663f799bd40aad92293194'
CHECKED_AT = '2026-11-28'
COUNTY = Path(__file__).resolve().parents[1] / 'states' / 'ma' / 'committee' / 'middlesex-county.json'
NAMES = [
    'Scott A. McCauley', 'Gerard Lehman', 'Marcy L. McCauley',
    'Stephen Nikitin', 'John Locke', 'Lois Nikitin',
    'Frank Marguerita', 'Philip Grady', 'Jeanne McCorry',
    'Teresa Grady', 'Robert McCorry', 'Deborah Fox',
    'Tania Alongi', 'Jean Kaye', 'Valerie Couture',
]


def main(pdf_path: Path) -> None:
    actual = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    if actual != SOURCE_SHA256:
        raise ValueError(f'Wakefield PDF checksum changed: {actual}')
    county = json.loads(COUNTY.read_text())
    unit = next(p for p in county['precincts'] if p['name'] == 'Wakefield Republican Town Committee')
    assert len(unit['seats']) == 35 and len(NAMES) == len(set(NAMES)) == 15
    assert all(seat['status'] in ('unknown', 'filled') for seat in unit['seats'])
    for seat, name in zip(unit['seats'], NAMES):
        seat.update(status='filled', holder=name, source_url=SOURCE_URL,
                    source_checked_at=CHECKED_AT)
    unnamed = unit['seats'][len(NAMES)]
    unnamed.update(status='filled', source_url=SOURCE_URL,
                   source_checked_at=CHECKED_AT)
    unnamed.pop('holder', None)
    source = next((source for source in county['sources'] if source['url'] == SOURCE_URL), None)
    if source is None:
        source = {
            'url': SOURCE_URL,
            'title': 'Wakefield Town Clerk 2026 campaign-finance archive: signed December 30, 2025 Republican town committee CPF 101 WTC membership update; 16 regular and three excluded associate members',
            'type': 'roster',
            'as_of': '2025-12-30',
            'checked_at': CHECKED_AT,
        }
        county['sources'].append(source)
    source['sha256'] = SOURCE_SHA256
    note = (' Wakefield town-clerk-hosted signed December 30, 2025 CPF 101 WTC '
            'lists 16 regular members. Fifteen names are legible and recorded; '
            'one member is counted filled without a holder name because the '
            'handwritten surname is unclear. Three associates are excluded. '
            'Unlisted positions remain unknown; later changes are unverified.')
    if note not in county['notes']:
        county['notes'] += note
    county['checked_at'] = CHECKED_AT
    county['totals']['filled'] = sum(s['status'] == 'filled' for p in county['precincts'] for s in p['seats'])
    county['totals']['unknown'] = sum(s['status'] == 'unknown' for p in county['precincts'] for s in p['seats'])
    assert county['totals']['seats'] == sum(county['totals'][key] for key in ('filled', 'empty', 'empty_no_filer', 'unknown'))
    COUNTY.write_text(json.dumps(county, indent=1, ensure_ascii=True) + '\n')
    print('Wakefield: 16 filled from 2025 filing; Middlesex totals', county['totals'])


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(f'Usage: {Path(sys.argv[0]).name} WAKEFIELD_2026_ARCHIVE.pdf')
    main(Path(sys.argv[1]))
