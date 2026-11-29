#!/usr/bin/env python3
"""Record the NH GOP's published 2026 local chairs without filling delegate seats.

Usage: python3 war_map/tools/import-new-hampshire-chairs.py SAVED-LOCAL-COMMITTEE.html [--write]

The 2024 party organizational statement apportions county/city members and
separately enumerates each local chair as ex-officio. The latter are documented
as leadership context, outside the apportioned seat inventory in these files.
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOURCE = 'https://nh.gop/local-committee/'
SHA256 = '75b91914602ec38ef8a9747e4a7946c2c2f58c13e7d935fbd942b3ecbacbd2b9'
CHECKED = '2026-11-28'
EXPECTED = {
    'Belknap County Chair': ('belknap', 'Paul Lange'),
    'Carroll County Chair': ('carroll', 'Brett Williams'),
    'Cheshire County Chair': ('cheshire', 'Anne Farrington'),
    'Coös County Chair': ('coos', 'Jeff Feller'),
    'Grafton County Chair': ('grafton', 'Matt Bjelobrk'),
    'Hillsborough County Chair': ('hillsborough', 'Danielle Pray'),
    'Merrimack County Chair': ('merrimack', 'Scott Maltzie'),
    'Rockingham County Chair': ('rockingham', 'Ravi Srinivasan'),
    'Strafford County Chair': ('strafford', 'Ken Hilton'),
    'Sullivan County Chair': ('sullivan', 'Jon Stone'),
    'Concord City Chair': ('merrimack', 'Andrew Georgevits'),
    'Manchester City Chair': ('hillsborough', 'Ken Tassey'),
    'Nashua City Chair': ('hillsborough', 'John Cawthron'),
    'Derry Town Chair': ('rockingham', 'Jodi Nelson'),
}
UNRESOLVED = {'Rockingham County Chair'}
NOTE = ('The state party local-committee page names the current county and '
        'city/town chairs, which are recorded separately as verified leadership. '
        'The party organizational statement enumerates chairpersons as ex-officio '
        'members outside the apportioned positions listed here; their names do '
        'not establish occupancy or vacancy of those positions.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('saved_html', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    raw = args.saved_html.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SHA256:
        raise ValueError(f'NH GOP local committee page hash changed: {digest}')
    pairs = re.findall(r'<h3[^>]*>([^<]+)</h3><div[^>]*>([^<]+)</div>', raw.decode())
    chairs = {html.unescape(role): html.unescape(name) for name, role in pairs if 'Chair' in role}
    if chairs != {role: name for role, (_, name) in EXPECTED.items()}:
        raise ValueError(f'NH GOP local chairs differ from checked roster: {chairs}')

    by_county = {}
    for role, (slug, name) in EXPECTED.items():
        if role in UNRESOLVED:
            continue
        by_county.setdefault(slug, []).append({
            'role': role, 'name': name, 'source_url': SOURCE, 'checked_at': CHECKED,
        })
    for slug, leaders in by_county.items():
        path = ROOT / 'states' / 'nh' / 'committee' / f'{slug}-county.json'
        doc = json.loads(path.read_text())
        if doc['county'].lower().split(' county')[0] != slug:
            raise ValueError(f'County slug differs: {path}')
        if doc['checked_at'] > CHECKED:
            raise ValueError(f'County check is newer than this source: {path}')
        doc['verified_leadership'] = leaders
        doc['sources'] = [s for s in doc['sources'] if s['url'] != SOURCE]
        doc['sources'].append({
            'url': SOURCE,
            'title': 'NH Republican Party local committee chairs; leadership context, not an apportioned-seat roster',
            'type': 'roster', 'as_of': CHECKED, 'sha256': SHA256,
        })
        if NOTE not in doc['notes']:
            doc['notes'] += ' ' + NOTE
        if slug == 'rockingham':
            conflict = (' The state party page calls the Rockingham chair Ravi Srinivasan, '
                        'while the county party 2025-2026 page calls its chair Srinivasan '
                        '“Ravi” Ravikumar. These names are not reconciled here; neither '
                        'is assigned to an apportioned seat.')
            if conflict not in doc['notes']:
                doc['notes'] += conflict
        if args.write:
            path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n')
    print(f'NH GOP local chair audit: {len(chairs)} source leaders; '
          f'{len(EXPECTED) - len(UNRESOLVED)} verified in county records, '
          'one conflicting name left unassigned across '
          f'{len(by_county)} counties'
          + ('; county records updated' if args.write else '; read-only'))


if __name__ == '__main__':
    main()
