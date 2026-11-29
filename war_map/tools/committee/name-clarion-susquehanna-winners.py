#!/usr/bin/env python3
"""Name already-filled Clarion and Susquehanna ballot seats from official PDFs.

Run with both county PDFs. Dry-run is the default; --write updates the county
files. The source editions are pinned by SHA-256 and every parsed ballot name
must match the reviewed precinct list. Write-ins remain unresolved.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'committee'
CHECKED = '2026-11-28'
SOURCES = {
    'clarion': {
        'url': 'https://cms9files.revize.com/clarioncountypa/calendar_app/Document%20Center/Department/Election/Archived%20Election%20Results/2024%20Primary%20County%20Wide%20Election%20Results.pdf',
        'sha256': 'a33148f9507ba4e9c554760c5f02e4f5171f42198512264be95833f9ba48d373',
        'election': 'April 23, 2024 General Primary',
        'names': {
            'Clarion Boro Third': ['John R Stroup', 'Starla Purinton'],
            'Clarion Twp First': ['Josh Bashline', 'Leonard Bashline'],
            'Clarion Twp Second': ['Mary Ann Stewart', 'Gary Sproul'],
            'Elk Twp': ['Jill Over'],
            'Highland Twp': ['Susan G Patton'],
            'Limestone Twp': ['Cherie A Gabreski', 'Gwen Pfaff-Wills'],
            'Madison Twp': ['Thomas L Aaron'],
            'New Bethlehem Boro': ['Colin Sheffer'],
            'Paint Twp': ['Arlene Crist', 'Rick Rathfon'],
            'Porter Twp East': ['Robert Leroy Tabler'],
            'Rimersburg Boro': ['Greg Mortimer', 'Janet Lorraine Barr'],
            'Salem Twp': ['Cindy Curran'],
            'Strattanville Boro': ['Carol Ann Miller', 'Rich McNaughton'],
            'Toby Twp': ['Daniel P George'],
        },
    },
    'susquehanna': {
        'url': 'https://susqco.com/getmedia/d5a1316c-a32e-496d-bd3c-9a0cac859a2c/2026-Primary-Official-Summary-Report.pdf',
        'sha256': '966bb2d346d37ab5f557f2c424db174ad3403f3536c8d616b0dd1bf6c15428ff',
        'election': 'May 19, 2026 General Primary',
        'names': {
            'BRIDGEWATER': ['JAN KRUPINSKI'],
            'BROOKLYN': ['BEVERLY A STEPNIAK', 'JENNY L PAYNE'],
            'CHOCONUT': ['EDWARD SHELP', 'WENDY ZAPOLSKI'],
            'FOREST CITY': ['JOHN KAMEEN'],
            'FOREST LAKE': ['KENNETH E CLARK'],
            'HALLSTEAD': ['ANGIE HALL'],
            'HARFORD': ['JOY PAYNE ALLEN'],
            'HERRICK': ['ROSEANN SWEGEL'],
            'JACKSON': ['CAROL CARPENTER'],
            'LATHROP': ['NONA WILLIAMS'],
            'LENOX': ['LEONARD WHEATLEY', 'TRESSA WITIAK'],
            'LIBERTY': ['CHERYL J CAMPBELL'],
            'MONTROSE 1W': ['DAVID DARROW'],
            'MONTROSE 2W': ['KAREN HINDS-STANKIEWICZ'],
            'NEW MILFORD BORO': ['JOYCE COBB'],
            'SILVER LAKE': ['MONICA L REDDING', 'MICHAEL L REDDING'],
        },
    },
}


def extract_text(path, sha256):
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        raise ValueError(f'{path}: official PDF SHA-256 changed; review the new edition')
    return subprocess.check_output(['pdftotext', '-raw', str(path), '-'], text=True)


def parse_names(county, text, names):
    for unit, expected in names.items():
        if county == 'clarion':
            header = f'Republican County Committee {unit} (REP) (Vote for 2)'
            start = text.find(header)
            if start < 0:
                raise ValueError(f'{county} {unit}: contest missing')
            end = text.find('Total Votes', start)
            section = text[start:end]
            rows = re.findall(r'^(.+?) REP ([\d,]+)$', section, re.M)
        else:
            header = f'{unit} MBR REP COMMITTEE\n(REPUBLICAN)'
            start = text.find(header)
            if start < 0:
                raise ValueError(f'{county} {unit}: contest missing')
            end = text.find('Total Votes', start)
            section = text[start:end]
            rows = re.findall(r'^([A-Z][A-Z .\'-]+) ([\d,]+) [\d.]+%$', section, re.M)
        found = [name for name, _ in rows]
        if found != expected:
            raise ValueError(f'{county} {unit}: expected {expected!r}, parsed {found!r}')
        write_in = re.search(r'^Write-in ([\d,]+)', section, re.M)
        if not write_in or not rows or min(int(v.replace(',', '')) for _, v in rows) <= int(write_in.group(1).replace(',', '')):
            raise ValueError(f'{county} {unit}: ballot winner not proved above all write-ins')


def update(county, spec, text, write):
    path = ROOT / f'{county}.json'
    doc = json.loads(path.read_text())
    if doc['county'].lower() != county or doc['election'] != spec['election']:
        raise ValueError(f'{county}: base record changed')
    parse_names(county, text, spec['names'])
    source = next((s for s in doc['sources'] if s['url'] == spec['url']), None)
    if not source or source['type'] != 'results':
        raise ValueError(f'{county}: official source missing')
    source['sha256'] = spec['sha256']
    precincts = {p['name']: p for p in doc['precincts']}
    if sum(map(len, spec['names'].values())) != doc['totals']['filled']:
        raise ValueError(f'{county}: filled count no longer matches source')
    for unit, names in spec['names'].items():
        filled = [s for s in precincts[unit]['seats'] if s['status'] == 'filled']
        if len(filled) != len(names):
            raise ValueError(f'{county} {unit}: seat count changed')
        for seat, name in zip(filled, names):
            if seat.get('holder') not in (None, name):
                raise ValueError(f'{county} {unit}: holder conflict')
            seat.update(holder=name, source_url=spec['url'], source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    caveat = (' Printed ballot winners are named from the SHA-pinned official results. '
              'Unresolved write-ins and later membership changes remain unknown.')
    if caveat not in doc['notes']:
        doc['notes'] += caveat
    if write:
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print(f'{county}: verified {doc["totals"]["filled"]} named ballot seats')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clarion-pdf', type=Path, required=True)
    parser.add_argument('--susquehanna-pdf', type=Path, required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    for county, path in [('clarion', args.clarion_pdf), ('susquehanna', args.susquehanna_pdf)]:
        spec = SOURCES[county]
        update(county, spec, extract_text(path, spec['sha256']), args.write)


if __name__ == '__main__':
    main()
