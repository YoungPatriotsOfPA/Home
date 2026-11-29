#!/usr/bin/env python3
"""Name Plymouth Republican town committee members from its April 2026 filing.

The town-clerk-hosted, signed CPF 101 WTC lists fourteen regular members.
The chair and treasurer are not added separately because the filing does not
establish that they occupy additional regular member seats. Six associate
members are also excluded. The reviewed scan's hash pins this edition.
"""

import hashlib
import json
import sys
from pathlib import Path


SOURCE_URL = 'https://plymouth-ma.gov/DocumentCenter/View/10448/2026-Republican-Town-Committee---Officer--Member-Update-PDF'
SOURCE_SHA256 = '8b15e223fabe0f492253a1e95962108824509ab62c37d589317dcb25b876994e'
CHECKED_AT = '2026-11-28'
COUNTY = Path(__file__).resolve().parents[1] / 'states' / 'ma' / 'committee' / 'plymouth-county.json'
NAMES = [
    'Christopher L. Mazzola Jr.', 'Eric Meschino', "Kala O'Donnell",
    'Mary Quinn', 'Mark Snyder', 'Donna Catherine Souza',
    'Charles F. Taormina Jr.', 'Linda Marie McAlduff',
    'Daniel M. Newell', 'Edmund Paul Payzant', 'Harry Edward Salerno',
    'Paul Francis Souza', 'Dee Wallace Spencer', 'Jared Valanzola',
]


def main(pdf_path: Path) -> None:
    digest = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f'Plymouth filing SHA-256 changed: {digest}')
    county = json.loads(COUNTY.read_text())
    unit = next(p for p in county['precincts'] if p['name'] == 'Plymouth Republican Town Committee')
    filled = [s for s in unit['seats'] if s['status'] == 'filled']
    assert len(filled) == len(NAMES) == len(set(NAMES)) == 14
    for seat, name in zip(filled, NAMES):
        if seat.get('holder') not in (None, name):
            raise ValueError(f'Conflicting Plymouth holder: {seat["holder"]}')
        seat.update(holder=name, source_url=SOURCE_URL, source_checked_at=CHECKED_AT)
    if not any(s['url'] == SOURCE_URL for s in county['sources']):
        county['sources'].append({
            'url': SOURCE_URL,
            'title': 'Plymouth Town Clerk, signed April 2, 2026 Republican town committee CPF 101 WTC membership update; 14 regular members, six excluded associates',
            'type': 'roster',
            'as_of': '2026-04-02',
            'sha256': SOURCE_SHA256,
        })
    note = (' Plymouth town-clerk-hosted April 2, 2026 signed membership '
            'update names the 14 members already counted filled from election '
            'results. The chair and treasurer are not counted separately; the '
            'secretary appears in the member list. Six associates are excluded. '
            'The other 21 authorized positions remain unverified, and later '
            'changes are not known.')
    if note not in county['notes']:
        county['notes'] += note
    county['checked_at'] = CHECKED_AT
    COUNTY.write_text(json.dumps(county, indent=1, ensure_ascii=True) + '\n')
    print('Plymouth: named 14 previously counted filled members')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(f'Usage: {Path(sys.argv[0]).name} PLYMOUTH_2026_FILING.pdf')
    main(Path(sys.argv[1]))
