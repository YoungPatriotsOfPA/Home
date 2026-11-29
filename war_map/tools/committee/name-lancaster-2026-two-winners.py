#!/usr/bin/env python3
"""Name two already-filled Lancaster committeewomen from the certified PDF.

Usage: python3 -I war_map/tools/committee/name-lancaster-2026-two-winners.py RESULTS.pdf [--write]
No seat status is changed. The official June 2, 2026 PDF edition is SHA-pinned.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/lancaster.json'
URL = 'https://electionresults.lancastercountypa.gov/cdn/results/01000000-0c90-bed5-2b89-08dc580b8c0e/Detailed%20Results_2b17c9e4-4bdc-46c9-8fac-fd472d371665.PDF'
SHA256 = 'd882b88083c5b8271cdf7dda51b1b2c5795d9979962fed39192bda2d3aaa54f3'
CHECKED = '2026-11-28'
WINNERS = {
    'EAST PETERSBURG BOROUGH - North District': (
        'REPUBLICAN COMMITTEEWOMAN EAST PETERSBURG BOROUGH - North',
        'Christine R Kowalski', 77),
    'EAST HEMPFIELD TWP Chestnut Ridge District': (
        'REPUBLICAN COMMITTEEWOMAN EAST HEMPFIELD TWP Chestnut Ridge',
        'Jennifer L Miller', 178),
}


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Lancaster result PDF edition changed; review before import')
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    for unit, (heading, winner, votes) in WINNERS.items():
        if text.count(heading) != 1:
            raise ValueError(f'{unit}: contest missing or duplicated')
        block = text.split(heading, 1)[1].split('Total Votes Cast', 1)[0]
        if not re.search(r'Vote For 1\s+TOTAL\s+' + re.escape(winner) +
                         r'\s+' + str(votes) + r'\s+Write-In\s+0\b', block):
            raise ValueError(f'{unit}: winner, votes, or write-in count changed')


def update(doc):
    if doc['county'] != 'Lancaster' or doc['totals']['seats'] != 480:
        raise ValueError('Lancaster inventory changed')
    if not any(s['url'] == URL and s.get('sha256') == SHA256 for s in doc['sources']):
        raise ValueError('Pinned county result source missing')
    precincts = {p['name']: p for p in doc['precincts']}
    named = 0
    for unit, (_, winner, _) in WINNERS.items():
        seat = next((s for s in precincts[unit]['seats']
                     if s['seat'] == 'Committeewoman'), None)
        if not seat or seat['status'] != 'filled' or seat.get('holder') not in (None, winner):
            raise ValueError(f'{unit}: existing seat evidence conflicts')
        named += not bool(seat.get('holder'))
        seat.update(holder=winner, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    sentence = (' Two previously unnamed filled committeewoman seats in East Petersburg '
                'North and East Hempfield Chestnut Ridge are named from their exact '
                'certified June 2, 2026 contest rows. Later membership changes are unknown.')
    if sentence not in doc['notes']:
        doc['notes'] += sentence
    return doc, named


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.results)
    doc, named = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print(f'Lancaster: {named} already-filled committeewomen named')


if __name__ == '__main__':
    main()
