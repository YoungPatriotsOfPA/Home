#!/usr/bin/env python3
"""Check Pike County's pinned 2026 official report and name its ballot winners.

Usage: python3 -I war_map/tools/committee/name-pike-2026-winners.py REPORT.pdf [--write]

The county elects five people in each municipal contest and five at large.
This importer names only ballot candidates whose votes exceed every possible
write-in total. It leaves the remaining seven positions unknown. The five
generic slots in a contest are display positions, not ranked offices.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/pike.json'
URL = ('https://www.pikepa.org/Document%20Center/Government/Election%20Office/'
       '2026/MAY%2019%202026%20OFFICIAL%20RESULTS.pdf')
SHA256 = '342b419ba08902af5c18d8d9d84a6b8a4a3540391f218c67717ae84d03ac9a5d'
CHECKED = '2026-11-28'
EXPECTED = {
    'COUNTY AT LARGE': (10, 5),
    'BLOOMING GROVE TWP': (10, 5),
    'DELAWARE TWP': (8, 5),
    'DINGMAN TWP': (8, 5),
    'GREENE TWP': (9, 5),
    'LACKAWAXEN TWP': (7, 5),
    'LEHMAN TWP': (4, 4),
    'MATAMORAS BORO': (4, 4),
    'MILFORD BORO': (5, 5),
    'MILFORD TWP': (6, 5),
    'PALMYRA TWP': (10, 5),
    'PORTER TWP': (0, 0),
    'SHOHOLA TWP': (7, 5),
    'WESTFALL TWP': (5, 5),
}


def extract(report):
    if hashlib.sha256(report.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Pike official report SHA-256 differs from reviewed edition')
    text = subprocess.check_output(['pdftotext', '-layout', str(report), '-'], text=True)
    headers = list(re.finditer(r'(?m)^([DR]) - (.+?) \(Vote for (\d+)\)\s*$', text))
    winners = {}
    for i, header in enumerate(headers):
        if header[1] != 'R' or 'COMMITTEEPERSON' not in header[2]:
            continue
        unit = header[2].replace(' COMMITTEEPERSON AT LARGE', ' AT LARGE').replace(' COMMITTEEPERSON', '')
        if unit not in EXPECTED or int(header[3]) != 5 or unit in winners:
            raise ValueError(f'unexpected or duplicate Pike contest: {header[2]}')
        block = text[header.end():headers[i + 1].start() if i + 1 < len(headers) else len(text)]
        before, after = block.split('Total Votes', 1)
        candidates = [(m[1].strip(), int(m[2].replace(',', ''))) for m in re.finditer(
            r'(?m)^(.+?)\s{2,}REP\s+(?:[\d,]+\s+){3}([\d,]+)\s*$', before)]
        if len(candidates) != EXPECTED[unit][0] or len({name for name, _ in candidates}) != len(candidates):
            raise ValueError(f'{unit}: candidate count or names changed')
        writeins = []
        for line in after.splitlines():
            if 'WRITE-IN' in line or 'Unresolved Write-In' in line:
                match = re.search(r'([\d,]+)\s*$', line)
                if match:
                    writeins.append(int(match[1].replace(',', '')))
        if not writeins:
            raise ValueError(f'{unit}: no write-in accounting')
        selected = sorted(candidates, key=lambda row: (-row[1], row[0]))[:5]
        if len(selected) != EXPECTED[unit][1]:
            raise ValueError(f'{unit}: winner count changed')
        if selected and (selected[-1][1] <= sum(writeins) or
                         len(candidates) > 5 and selected[-1][1] == sorted(candidates, key=lambda row: -row[1])[5][1]):
            raise ValueError(f'{unit}: winner cutoff is uncertain')
        winners[unit] = [name for name, _ in selected]
    if set(winners) != set(EXPECTED) or sum(map(len, winners.values())) != 63:
        raise ValueError('Pike committee contest coverage changed')
    return winners


def update(doc, winners):
    if doc['county'] != 'Pike' or doc['method'] != 'election_results' or doc['as_of'] != '2026-06-01':
        raise ValueError('Pike county base evidence changed')
    if doc['totals'] != {'precincts': 13, 'seats': 70, 'filled': 63, 'empty': 0,
                         'empty_no_filer': 0, 'unknown': 7}:
        raise ValueError('Pike county seat totals changed')
    source = next((item for item in doc['sources'] if item['url'] == URL), None)
    if not source or source['type'] != 'results':
        raise ValueError('Pike official result source missing')
    source['sha256'] = SHA256
    by_unit = {p['name']: p for p in doc['precincts']}
    if set(by_unit) != set(EXPECTED):
        raise ValueError('Pike county units changed')
    for unit, names in winners.items():
        seats = by_unit[unit]['seats']
        if len(seats) != 5 or [s['status'] for s in seats] != (['filled'] * len(names) + ['unknown'] * (5 - len(names))):
            raise ValueError(f'{unit}: seat status changed')
        for seat, name in zip(seats, names):
            if seat.get('holder') not in (None, name):
                raise ValueError(f'{unit}: existing holder conflicts with report')
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    extra = (' The SHA-pinned June 1, 2026 official report names all 63 ballot winners. '
             'Their names are stored in arbitrary display slots within each vote-for-five contest; '
             'the slots are not ranked offices. The four Lehman and four Matamoras ballot winners '
             'are named, while each fifth seat remains unknown because write-in votes were cast. '
             'All five Porter seats remain unknown; named write-in votes do not establish certified winners.')
    if extra not in doc['notes']:
        doc['notes'] += extra
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    winners = extract(args.report)
    doc = update(json.loads(COUNTY.read_text()), winners)
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print(f'Pike: {sum(map(len, winners.values()))} named ballot winners verified; seven seats remain unknown')


if __name__ == '__main__':
    main()
