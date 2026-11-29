#!/usr/bin/env python3
"""Name six already-filled Lawrence seats from the county's November 2026 roster.

Usage: python3 -I war_map/tools/committee/name-lawrence-2026-roster.py ROSTER.pdf [--write]
The PDF edition is pinned by SHA-256. No seat status is changed.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/lawrence.json'
URL = 'https://lawrencecountypa.gov/getmedia/22a187c1-6e6d-4ea9-88a4-d7db094171e9/REPUBLICAN-COUNTY-COMMITTEE-2026-updated-NOV-19-2026.pdf'
SHA256 = '0c9f2330be02b45adadfea79530a12e878d9b111839ad224e14bcd27310ed4e1'
CHECKED = '2026-11-28'

# District, exact PDF roster names, and their positions in the two-seat unit.
MEMBERS = {
    'PERRY TOWNSHIP 1ST DISTRICT': ((0, 'BRIAN BUSH'), (1, 'KAYLA LUCY')),
    'PERRY TOWNSHIP 2ND DISTRICT': ((0, 'KAREN PARSON'), (1, 'SUZANNE J. HAYDEN')),
    'PULASKI TOWNSHIP 2ND DISTRICT': ((0, 'CHRISTINE WAGNER'),),
    'PULASKI TOWNSHIP 3RD DISTRICT': ((1, 'LEWIS GRELL'),),
}


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Lawrence PDF edition/hash changed; review before import')
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    perry = text.split('PERRY TOWNSHIP', 1)[1].split('PLAIN GROVE TOWNSHIP', 1)[0]
    pulaski = text.split('PULASKI TOWNSHIP', 1)[1].split('SCOTT TOWNSHIP', 1)[0]
    checks = {
        'PERRY TOWNSHIP 1ST DISTRICT': perry.split('1ST DISTRICT', 1)[1].split('2ND DISTRICT', 1)[0],
        'PERRY TOWNSHIP 2ND DISTRICT': perry.split('2ND DISTRICT', 1)[1],
        'PULASKI TOWNSHIP 2ND DISTRICT': pulaski.split('2ND DISTRICT', 1)[1].split('3RD DISTRICT', 1)[0],
        'PULASKI TOWNSHIP 3RD DISTRICT': pulaski.split('3RD DISTRICT', 1)[1],
    }
    for unit, members in MEMBERS.items():
        for _, name in members:
            if checks[unit].count(name) != 1:
                raise ValueError(f'{unit}: missing or duplicate name {name}')


def update(doc):
    if doc['county'] != 'Lawrence' or doc['totals']['seats'] != 150:
        raise ValueError('Lawrence base inventory changed')
    source = next((s for s in doc['sources'] if s['url'] == URL and s['type'] == 'roster'), None)
    if not source or source['as_of'] != '2026-11-19':
        raise ValueError('Current county roster source missing')
    source['sha256'] = SHA256
    precincts = {p['name']: p for p in doc['precincts']}
    named = 0
    for unit, members in MEMBERS.items():
        seats = precincts[unit]['seats']
        if len(seats) != 2:
            raise ValueError(f'{unit}: unexpected seat count')
        for index, name in members:
            seat = seats[index]
            if seat['status'] != 'filled' or seat.get('holder') not in (None, name):
                raise ValueError(f'{unit}: existing seat evidence conflicts')
            named += not bool(seat.get('holder'))
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    sentence = (' Six previously unnamed filled seats in Perry and Pulaski townships are named '
                'from the county roster revised November 19, 2026. This roster is a dated '
                'snapshot; later changes are not inferred.')
    if sentence not in doc['notes']:
        doc['notes'] += sentence
    return doc, named


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roster', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.roster)
    doc, named = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print(f'Lawrence: {named} previously unnamed filled seats matched to county roster')


if __name__ == '__main__':
    main()
