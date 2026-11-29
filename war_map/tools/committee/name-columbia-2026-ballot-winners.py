#!/usr/bin/env python3
"""Name Columbia PA's 26 already-counted ballot winners from its certified 2026 PDF.

Usage: python3 -I war_map/tools/committee/name-columbia-2026-ballot-winners.py REPORT.pdf [--write]
The PDF is the county's June 4 certified primary summary. Write-in names are
excluded because the report does not establish their eligibility or acceptance.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/columbia.json'
URL = 'https://columbiapa.org/voter/2026/2026GeneralPrimaryCertifiedResults.pdf'
SHA256 = 'd63d1809f1895bddf91d1605a977e98acb4becd30a0994aeea1c07f4a1ab0987'
CHECKED = '2026-11-28'
HEADING = re.compile(r'COMMITTEE PERSON (?:REPUBLICAN|REPULICAN|RUBLICAN) (.+)')
VOTE = re.compile(r'(.+?)\s+(\d+)\s+\d+(?:\.\d+)?%$')


def extract(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Columbia PDF does not match pinned June 4 edition')
    text = subprocess.check_output(['pdftotext', '-raw', str(path), '-'], text=True)
    lines = text.replace('\x0c', '\n').splitlines()
    candidates = {}
    for i, line in enumerate(lines):
        match = HEADING.fullmatch(line)
        if not match:
            continue
        district = match.group(1)
        names = []
        for row in lines[i + 1:]:
            if row.endswith('Total Votes'):
                break
            vote = VOTE.fullmatch(row)
            if vote and '(WI)' not in row and vote.group(1) != 'Write-in':
                if int(vote.group(2)) <= 0:
                    raise ValueError(f'{district}: zero-vote ballot candidate')
                names.append(vote.group(1).title())
        if district in candidates:
            raise ValueError(f'duplicate district: {district}')
        candidates[district] = names
    if len(candidates) != 42 or sum(map(len, candidates.values())) != 26:
        raise ValueError('Expected 42 districts and 26 named ballot candidates')
    return candidates


def update(doc, candidates):
    if doc['county'] != 'Columbia' or doc['as_of'] != '2026-06-04':
        raise ValueError('Columbia base evidence changed')
    if doc['totals'] != {'precincts': 42, 'seats': 84, 'filled': 26,
                         'empty': 9, 'empty_no_filer': 0, 'unknown': 49}:
        raise ValueError('Columbia seat totals changed')
    source = next((s for s in doc['sources'] if s['url'] == URL), None)
    if source is None or source['type'] != 'results':
        raise ValueError('County certified results source missing')
    source['sha256'] = SHA256
    districts = {p['name']: p for p in doc['precincts']}
    if districts.keys() != candidates.keys():
        raise ValueError('PDF and county data district names differ')
    for district, names in candidates.items():
        filled = [s for s in districts[district]['seats'] if s['status'] == 'filled']
        if len(filled) != len(names):
            raise ValueError(f'{district}: ballot names do not match filled seats')
        for seat, name in zip(filled, names):
            if seat.get('holder') not in (None, name):
                raise ValueError(f'{district}: conflicting holder')
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    note = (' The 26 already-counted ballot winners are named from the county\'s '
            'certified June 4 report; this election snapshot does not establish '
            'whether each still serves after later resignations or appointments.')
    if note not in doc['notes']:
        doc['notes'] += note
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc = update(json.loads(COUNTY.read_text()), extract(args.report))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Columbia: verified 42 districts and 26 named ballot winners')


if __name__ == '__main__':
    main()
