#!/usr/bin/env python3
"""Name Rockland NY's 29 already-counted 2026 GOP committee winners.

Usage: python3 -I war_map/tools/committee/name-rockland-ny-2026-winners.py RESULTS.pdf [--write]
The county's official summary PDF is SHA-pinned. No seat statuses are changed.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'states/ny/committee/rockland-county.json'
URL = ('https://app.enhancedvoting.com/cdn/results/f618f39e-2c4d-4aef-bc04-95cb530a29f9/'
       'Summary%20Results%20with%20Contest-Level%20Details_ccb6360c-53ff-4291-9305-e9d3708313f1.PDF')
SHA256 = '30d3a531d0560bebd5e0e06068564587bcd53d1dbbd95cd77c2936c06f55b3be'
CHECKED = '2026-11-28'

# County district key -> PDF contest heading and the portal-designated winners.
# The Clarkstown contest has four candidates tied at two votes for its final
# three positions. Only the eight-vote candidate was designated a winner.
WINNERS = {
    'Clarkstown ED 29': ('C-29 Clarsktown 29', ('Robert J. Hannes',)),
    'Stony Point ED 1': ('SP-1 Stony Point 1', ('June L. Jobson', 'Austin Reynolds', 'Kenneth Javenes', 'Douglas J. Jobson')),
    'Stony Point ED 2': ('SP-2 Stony Point 2', ('Karl C. Javenes', 'William A. Dwyer', 'Eric W. Jaslow', 'Kerri Alessi')),
    'Stony Point ED 7': ('SP-7 Stony Point 7', ('Hazel Pierson', 'Michael J. Fennessey', 'Dennis W. Stoll', 'Jeffery Thomas')),
    'Stony Point ED 9': ('SP-9 Stony Point 9', ("Daniel J. O'Kane Jr.", 'Christopher M. Gustavsen', 'Paul T. Joachim', 'Stephen Fiscus')),
    'Stony Point ED 10': ('SP-10 Stony Point 10', ('James C. Purcell', 'Joseph C. Segelbacher', 'Keith Williams', 'Joseph Leone')),
    'Stony Point ED 11': ('SP-11 Stony Point 11', ('Mary C. Rowan', 'Andrew J. Smith', 'Aidan M. Rowan', 'Patrick J. Walsh')),
    'Stony Point ED 14': ('SP-14 Stony Point 14', ('Jake Cataldo', 'Michael C. Ferguson', 'Sam Matthews', 'Janet R. Sullivan')),
}


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Rockland PDF edition changed; review the official result')
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    for unit, (heading, names) in WINNERS.items():
        marker = 'REP Member of County Committee ' + heading
        if text.count(marker) != 1:
            raise ValueError(f'{unit}: result contest missing or duplicated')
        segment = text.split(marker, 1)[1].split('REP Member of County Committee ', 1)[0]
        if not re.search(r'Vote for 4\s+Election Districts Reported 1 of 1', segment):
            raise ValueError(f'{unit}: incomplete district result')
        for name in names:
            if len(re.findall(r'(?m)^\s*' + re.escape(name) + r' \(Republican\)\s+\d+', segment)) != 1:
                raise ValueError(f'{unit}: winner {name} missing or duplicated')
    return text


def update(doc):
    if doc['county'] != 'Rockland County' or doc['coverage'] != 'partial':
        raise ValueError('Rockland base record changed')
    if doc['totals']['seats'] != 1067 or doc['totals']['filled'] != 29:
        raise ValueError('Rockland base allocation or winner count changed')
    precincts = {p['name']: p for p in doc['precincts']}
    for unit, (_, names) in WINNERS.items():
        seats = [s for s in precincts[unit]['seats'] if s['status'] == 'filled']
        if len(seats) != len(names):
            raise ValueError(f'{unit}: existing filled count differs from official results')
        for seat, name in zip(seats, names):
            if seat.get('holder') not in (None, name):
                raise ValueError(f'{unit}: existing holder conflicts with PDF')
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    source = {
        'url': URL,
        'title': 'Rockland County 2026 Primary OFFICIAL RESULTS PDF, summary by contest, updated July 10, 2026',
        'type': 'results',
        'as_of': '2026-07-10',
        'sha256': SHA256,
    }
    if not any(s['url'] == URL for s in doc['sources']):
        doc['sources'].append(source)
    elif source not in doc['sources']:
        raise ValueError('Existing Rockland result source metadata differs')
    doc['checked_at'] = CHECKED
    note = (' All 29 already-counted official portal winners in eight contested districts '
            'are now named from the SHA-pinned July 10 result PDF. Clarkstown ED 29 '
            'has only one designated winner; four candidates tied for its other three '
            'positions, which remain unknown. The countywide 1,050-versus-1,067 '
            'allocation discrepancy remains unresolved, so coverage stays partial.')
    if note not in doc['notes']:
        doc['notes'] += note
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.results)
    doc = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Rockland NY: 29 official committee winners verified')


if __name__ == '__main__':
    main()
