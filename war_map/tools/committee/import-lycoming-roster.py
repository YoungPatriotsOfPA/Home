#!/usr/bin/env python3
"""Reconcile Lycoming County's current committee roster with its 2026 seat inventory.

Download the PDF linked as "Republican Committee" from the county Voter Services
page, then run `pdftotext -raw roster.pdf roster.txt` and pass that text file here.
Run without --write to inspect the reconciliation; --write updates the county
file and its summary must then be rebuilt with build.mjs.
"""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/lycoming.json'
SOURCE_URL = 'https://www.lycomingcountypa.gov/Documents/Government/Departments/Voter%20Services/RepublicanCommittee.pdf'


def normalized(name):
    name = name.lower().replace('wmspt', 'williamsport')
    name = re.sub(r'\btwp\b', 'township', name)
    name = re.sub(r'\bboro\b', 'borough', name)
    if name not in ('muncy township', 'muncy borough'):
        name = re.sub(r'\b(township|borough)\b', '', name)
    return ' '.join(name.split())


def roster_units(text):
    if 'Lycoming County Office of Voter Services' not in text or 'Terms Expire May 21, 2030' not in text:
        raise ValueError('Unexpected Lycoming roster or committee term')
    stamps = re.findall(r'(\d{2}/\d{2}/20\d{2}) \d{2}:\d{2}:\d{2} [AP]M Page [1-4] of 4', text)
    if len(stamps) != 4 or len(set(stamps)) != 1:
        raise ValueError(f'Expected four pages with one 2026 print date: {stamps}')
    lines = [line.strip() for line in text.replace('\f', '\n').splitlines() if line.strip()]
    units = []
    index = 0
    while index < len(lines):
        if index + 2 < len(lines) and all(lines[index + n].endswith(' Committee Member') for n in (1, 2)):
            units.append((lines[index], [lines[index + n][:-len(' Committee Member')] for n in (1, 2)]))
            index += 3
        else:
            index += 1
    if len(units) != 80 or len({normalized(name) for name, _ in units}) != 80:
        raise ValueError(f'Expected 80 distinct roster precincts: {len(units)}')
    return dict((normalized(name), members) for name, members in units), datetime.strptime(stamps[0], '%m/%d/%Y').date().isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('text', type=Path, help='Output of pdftotext -raw on county PDF')
    parser.add_argument('--pdf', type=Path, help='Source PDF to hash for provenance')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    units, as_of = roster_units(args.text.read_text())
    county = json.loads(COUNTY.read_text())
    precincts = county['precincts']
    if len(precincts) != 80 or {normalized(p['name']) for p in precincts} != set(units):
        raise ValueError('Current roster precincts do not exactly match official result inventory')
    if args.write and not args.pdf:
        raise ValueError('--write requires --pdf for a source hash')
    for precinct in precincts:
        members = units[normalized(precinct['name'])]
        if len(precinct['seats']) != 2:
            raise ValueError(f'Expected two positions in {precinct["name"]}')
        precinct['seats'] = [
            {'seat': f'Member {index}', 'status': 'empty' if member == 'Vacant' else 'filled',
             **({} if member == 'Vacant' else {'holder': member})}
            for index, member in enumerate(members, 1)
        ]
    filled = sum(s['status'] == 'filled' for p in precincts for s in p['seats'])
    empty = sum(s['status'] == 'empty' for p in precincts for s in p['seats'])
    if filled + empty != 160:
        raise ValueError(f'Unexpected reconciled totals: {filled} filled, {empty} empty')
    county['method'] = 'roster'
    county['as_of'] = as_of
    county['checked_at'] = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    county['sources'] = [source for source in county['sources'] if source['url'] != SOURCE_URL]
    county['sources'].append({
        'url': SOURCE_URL,
        'title': f'Lycoming County Office of Voter Services, Republican Committee roster, 2026-2030 term, printed {as_of}',
        'type': 'roster', 'as_of': as_of,
        **({'sha256': hashlib.sha256(args.pdf.read_bytes()).hexdigest()} if args.pdf else {}),
    })
    county['totals'].update({'filled': filled, 'empty': empty, 'empty_no_filer': 0, 'unknown': 0})
    county['notes'] = (
        f'The county Voter Services 2026-2030 Republican Committee roster, printed {as_of}, '
        'lists exactly two positions in each of the 80 precincts in the official 2026 primary inventory. '
        f'It explicitly labels {filled} members and {empty} vacancies as of that print date. The roster calls both positions '
        '"Committee Member" and does not assign the election ballot\'s male/female labels to named members; '
        'positions are listed as Member 1 and Member 2 in roster order. Later appointments are not captured.'
    )
    print(json.dumps({'precincts': len(precincts), 'seats': 160, 'filled': filled, 'empty': empty, 'as_of': as_of}))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=2) + '\n')


if __name__ == '__main__':
    main()
