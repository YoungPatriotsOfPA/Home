#!/usr/bin/env python3
"""Reconcile Union County NJ's June 26, 2026 clerk roster with the 2026 primary inventory.

Usage: python3 -I war_map/tools/refresh-union-nj-committee-roster.py ROSTER.pdf
Requires pdftotext. The PDF must be the pinned official file below. Names and addresses
are read only to classify named versus VACANT rows; they are not saved.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/nj/committee/union-county.json'
URL = 'https://unioncountyvotes.com/wp-content/uploads/2026/06/REP-COUNTY-COMMITTEE-2026-2030-6-26-26.pdf'
SHA256 = '7a586f13efcfaedf2abab75a222bd602d145e9cf248940556d423f9f4618ca53'
pdf = Path(sys.argv[1])
if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA256:
    raise ValueError('Union County roster differs from the reviewed June 26 PDF')
pages = subprocess.check_output(['pdftotext', '-layout', str(pdf), '-'], text=True).split('\f')
if 'JUNE 2026 TO JUNE 2030' not in pages[0] or 'Revised June 26, 2026' not in pages[0]:
    raise ValueError('Unexpected roster cover')

roster = {}
town = ward = None
unresolved = []
for page in pages[2:]:
    lines = page.splitlines()
    for i, line in enumerate(lines):
        item = line.strip()
        municipality = re.match(r'^(?:TOWNSHIP|BOROUGH|CITY|TOWN) OF (.+)$', item)
        if municipality:
            town, ward = municipality[1].title(), None
            continue
        ward_row = re.match(r'^WARD (\d+)$', item)
        if ward_row:
            ward = int(ward_row[1])
            continue
        district = re.match(r'^D(\d+)\s+(.+)$', item)
        if not district:
            continue
        if not town:
            raise ValueError(f'District before municipality: {item}')
        key = f'{town} ' + (f'Ward {ward} ' if ward else '') + f'District {int(district[1])}'
        if key in roster:
            raise ValueError(f'Duplicate district: {key}')
        second = next((row.strip() for row in lines[i + 1:] if row.strip()), '')
        if not second or re.match(r'^D\d+\s', second) or second.startswith(
            ('June ', 'REPUBLICAN', 'WARD ', 'TOWNSHIP', 'BOROUGH', 'CITY', 'TOWN')
        ):
            second_status = 'unknown'
            unresolved.append(key)
        else:
            second_status = 'empty' if second.startswith('VACANT') else 'filled'
        first_status = 'empty' if district[2].strip().startswith('VACANT') else 'filled'
        roster[key] = [first_status, second_status]

doc = json.loads(TARGET.read_text())
existing = {row['name']: row for row in doc['precincts']}
missing = set(existing) - set(roster)
extra = set(roster) - set(existing)
if len(roster) != 434 or missing != {
    'Roselle Park Ward 2 District 3', 'Roselle Park Ward 2 District 4'
} or extra != {
    'Roselle Park Ward 2 District 1', 'Roselle Park Ward 2 District 2'
} or unresolved != ['Elizabeth Ward 2 District 3']:
    raise ValueError(f'Roster/primary district reconciliation changed: {len(roster)=}, {missing=}, {extra=}, {unresolved=}')

for key, statuses in roster.items():
    if key not in existing:
        continue
    seats = existing[key]['seats']
    if len(seats) != 2:
        raise ValueError(f'Unexpected seat count: {key}')
    if sum(s['status'] == 'filled' for s in seats) > statuses.count('filled'):
        raise ValueError(f'Roster loses a certified primary winner: {key}')
    # Generic Member seats have no documented gender or fixed order.
    for seat, status in zip(seats, sorted(statuses, key=('filled', 'empty', 'unknown').index)):
        seat['status'] = status

doc['checked_at'] = '2026-11-28'
doc['method'] = 'roster'
doc['as_of'] = '2026-06-26'
doc['sources'] = [source for source in doc['sources'] if source.get('url') != URL]
roster_source = {
    'url': URL,
    'title': 'Union County Clerk Republican County Committee roster, cover revised June 26, 2026 for June 2026–June 2030; interior term heading is stale',
    'type': 'roster',
    'as_of': '2026-06-26',
    'sha256': SHA256,
}
doc['sources'] = [source for source in doc['sources'] if source['url'] != URL] + [roster_source]
counts = [seat['status'] for row in doc['precincts'] for seat in row['seats']]
doc['totals'] = {'precincts': len(doc['precincts']), 'seats': len(counts), **{
    status: counts.count(status) for status in ('filled', 'empty', 'empty_no_filer', 'unknown')
}}
doc['coverage'] = 'full'
doc['coverage_note'] = (
    'The June 26 county-clerk roster covers 432 of the 434 districts in the certified 2026 primary inventory. '
    'Roselle Park Ward 2 has two conflicting district numbers between sources, so those four seats retain their '
    'primary-result statuses. One Elizabeth roster row has no second member or VACANT marker and remains unknown. '
    'Later appointments and resignations are unverified.'
)
doc['notes'] = (
    'The 2026 primary established 434 election districts and two committee seats per district. The county clerk’s '
    'June 26 roster cover says June 2026–June 2030, and its entries differ materially from the February 2026 '
    '2024–2026 roster; the interior pages still carry a 2024–2026 heading, likely an uncorrected template. '
    'The June 2026 roster agrees with sampled primary ballot names, including Berkeley Heights Districts 1 and 2. '
    'For matching districts, named roster entries are filled and explicit VACANT entries are empty as of June 26. '
    'Neither name nor sex is inferred for generic Member slots. The roster labels Roselle Park Ward 2 as Districts '
    '1–2 whereas the primary results label it Districts 3–4; those four seats use the conservative primary result '
    'statuses. Elizabeth Ward 2 District 3 has only one roster entry, so its second seat remains unknown. '
    'The roster is a dated snapshot, not proof of occupancy on November 28, 2026.'
)
TARGET.write_text(json.dumps(doc, indent=2) + '\n')
print(TARGET, doc['totals'])
