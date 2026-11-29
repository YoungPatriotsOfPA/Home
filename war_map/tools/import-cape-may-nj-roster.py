#!/usr/bin/env python3
"""Import Cape May's public 2024–28 county committee roster.

Save the PDF linked from the county election board's Republican Party page and run:

  python3 -I war_map/tools/import-cape-may-nj-roster.py ROSTER.pdf --write

The importer verifies the PDF edition and district mapping. Unlisted seats stay
unknown: omission from the roster is not a clerk-certified vacancy finding.
"""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/nj/committee/cape-may-county.json'
ROSTER_URL = 'https://www.capemaycountyvotes.com/wp-content/uploads/2026/06/2024-2028-Republican-Committee-WEB-FORM.pdf'
ROSTER_SHA256 = '12ccfea652f80c6b296530b67dc4effc0d11c04db15c8c32840a8d1581e9fd01'
BYLAWS_URL = 'https://www.capemaycountyvotes.com/wp-content/uploads/2024/10/CMCRRO-Bylaws-Revised-10-28-24.pdf'
BYLAWS_SHA256 = '168de9a527b4bd26794ba221c48963aeaf4cbcc679d3e8f7c35a8a3298565e6a'
CHECKED = '2026-11-28'


def key(label):
    label = label.lower().replace('city of ocean', 'ocean city')
    for token in ('township of ', 'borough of ', 'city of ', ' township'):
        label = label.replace(token, '')
    label = label.replace('district', 'd').replace('ward', 'w')
    return re.sub(r'[^a-z0-9]', '', label)


def roster_rows(pdf):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != ROSTER_SHA256:
        raise ValueError(f'Unexpected roster SHA-256: {digest}')
    extracted = subprocess.run(['pdftotext', '-layout', str(pdf), '-'],
                               check=True, capture_output=True, text=True).stdout
    if '2024 – 2028 Republican Executive and County Committee' not in extracted:
        raise ValueError('Roster title missing')
    rows = []
    for line in extracted.splitlines():
        if 'County Committee Member' not in line:
            continue
        parts = re.split(r'\s{2,}County Committee Member\s{2,}', line.strip())
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise ValueError(f'Could not parse member row: {line}')
        rows.append(tuple(parts))
    if len(rows) != 216 or len({label for label, _ in rows}) != 117:
        raise ValueError(f'Unexpected roster size: {len(rows)} members')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roster_pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    data = json.loads(COUNTY.read_text())
    if len(data['precincts']) != 127 or data['seats_per_precinct'] != 2:
        raise ValueError('Historical 2024 committee inventory changed')
    index = {key(p['name']): p for p in data['precincts']}
    if len(index) != 127:
        raise ValueError('Nonunique normalized district labels')
    mapped = defaultdict(list)
    for label, name in roster_rows(args.roster_pdf):
        district = key(label)
        if district not in index:
            raise ValueError(f'Unmatched roster district: {label}')
        mapped[district].append(name)
    if any(len(names) > 2 for names in mapped.values()):
        raise ValueError('More than two members in a district')
    matched_districts = len(mapped)
    for district, precinct in index.items():
        names = mapped.get(district, [])
        precinct['seats'] = [
            {'seat': 'Member', 'status': 'filled', 'holder': name,
             'source_url': ROSTER_URL, 'source_checked_at': CHECKED}
            for name in names
        ] + [{'seat': 'Member', 'status': 'unknown'} for _ in range(2-len(names))]
    sources = [s for s in data['sources'] if s['url'] not in (ROSTER_URL, BYLAWS_URL)]
    sources.extend([
        {'url': ROSTER_URL, 'title': 'Cape May County Board of Elections 2024–2028 Republican Executive and County Committee roster; 216 named district members, printed June 26, 2026', 'type': 'roster', 'as_of': '2026-06-26', 'sha256': ROSTER_SHA256},
        {'url': BYLAWS_URL, 'title': 'Cape May County Regular Republican Organization bylaws, revised October 28, 2024; Article III sets district membership and municipal vacancy appointments', 'type': 'rules', 'as_of': '2024-10-28', 'sha256': BYLAWS_SHA256},
    ])
    data['sources'] = sources
    data['checked_at'] = CHECKED
    data['method'] = 'roster'
    data['as_of'] = '2026-06-26'
    data['totals'] = {'precincts': 127, 'seats': 254, 'filled': 216,
                      'empty': 0, 'empty_no_filer': 0, 'unknown': 38}
    data['coverage'] = 'full'
    data['coverage_note'] = ('The 2024–2028 term has 127 election-year committee units with two positions each. The June 26, 2026 election-board roster names 216 members in 117 units; 38 occupants remain unknown. A 2026 polling-place notice changes one Lower Township district label, but the current committee roster retains the 2024 label. Unit labels refer to the 2024 committee election; the 2026 polling change does not establish an additional midterm committee seat.')
    data['notes'] = ('New Jersey R.S.19:5-3 provides one male and one female committee member per party-certified unit, certified before April 1 in the committee election year. Article III of the county GOP bylaws fixes a four-year committee term and district membership. The 2024 primary report has 127 Vote For 2 committee contests, establishing 254 positions for the 2024–2028 term. The county election board published a 2024–2028 roster, printed June 26, 2026; this importer matches its 216 named members to those term units. The 38 unlisted positions remain occupancy-unknown because omission is not a certified vacancy. The board roster retains Lower Township Ward 2 District 11, whereas the 2026 polling notice lists Ward 1 District 9 instead; future committee-election allocation must be checked before the 2028 refresh. The separate verified chair is not counted as an additional district seat.')
    if args.write:
        COUNTY.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'roster_url': ROSTER_URL, 'as_of': '2026-06-26',
                      'checked_at': CHECKED, 'named_members': 216,
                      'matched_districts': matched_districts, 'occupancy_unknown': 38,
                      'term_inventory_complete': True,
                      'next_term_allocation_verified': False, 'written': args.write}))


if __name__ == '__main__':
    main()
