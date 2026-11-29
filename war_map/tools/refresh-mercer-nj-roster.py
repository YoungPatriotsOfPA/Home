#!/usr/bin/env python3
"""Reconcile Mercer County NJ's dated Republican committee XLS roster.

Install the read-only parser with ``python3 -m pip install xlrd==2.0.2``.
Save the official workbook linked as "Republican County Committee" at
https://www.mercercounty.org/government/county-clerk/elections/election-related-links
Then run:
  python3 war_map/tools/refresh-mercer-nj-roster.py roster.xls --checked-at YYYY-MM-DD
  python3 war_map/tools/refresh-mercer-nj-roster.py roster.xls --checked-at YYYY-MM-DD --write

Only the first four columns are read. Addresses and contact details are ignored.
A blank roster row is unknown, never proof of a vacancy. All 249 district
allocations are checked before a county file is written.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime
import hashlib
import json
from pathlib import Path

try:
    import xlrd
except ImportError as exc:
    raise SystemExit('Install xlrd==2.0.2 to read the county XLS file') from exc

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/nj/committee/mercer-county.json'
SOURCE = 'https://www.mercercounty.org/home/showpublisheddocument/29979/639283496624070000'
MUNICIPALITY = {
    'Ewing': 'Ewing Twp',
    'Hamilton': 'Hamilton Twp',
    'Hightstown': 'Hightstown Boro',
    'Lawrence': 'Lawrence Twp',
    'Pennington': 'Pennington Boro',
    'Robbinsville': 'Robbinsville Twp',
}


def refresh(path, checked_at, write):
    raw = path.read_bytes()
    sheet = xlrd.open_workbook(file_contents=raw).sheet_by_index(0)
    title = str(sheet.cell_value(0, 0)).strip()
    if not title.startswith('Republican County Committee - '):
        raise ValueError('wrong workbook title')
    source_date = datetime.strptime(title.split(' - ', 1)[1], '%B %d, %Y').date()
    roster = defaultdict(list)
    for row in range(2, sheet.nrows):
        municipality, district, first, last = [sheet.cell_value(row, col) for col in range(4)]
        if not isinstance(district, (int, float)):
            continue  # municipality chair or separator; neither is a district seat
        if int(district) != district:
            raise ValueError(f'noninteger district at row {row + 1}')
        name = ' '.join(f'{str(first).strip()} {str(last).strip()}'.split())
        key = f'{MUNICIPALITY.get(str(municipality).strip(), str(municipality).strip())} {int(district)}'
        roster[key].append(name)
    if len(roster) != 249 or any(len(names) != 2 for names in roster.values()):
        raise ValueError('expected 249 districts with exactly two rows each')
    data = json.loads(COUNTY.read_text())
    existing = {unit['name']: unit for unit in data['precincts']}
    if set(existing) - set(roster):
        raise ValueError(f'old districts absent from roster: {sorted(set(existing) - set(roster))}')
    new = set(roster) - set(existing)
    if new and new != {f'West Windsor {n}' for n in range(17, 23)}:
        raise ValueError(f'unexpected added districts: {sorted(new)}')
    for name in sorted(new, key=lambda s: int(s.rsplit(' ', 1)[1])):
        data['precincts'].append({'name': name, 'seats': [
            {'seat': 'Member', 'status': 'unknown'},
            {'seat': 'Member', 'status': 'unknown'},
        ]})
    for unit in data['precincts']:
        names = roster[unit['name']]
        if len(unit['seats']) != 2:
            raise ValueError(f'{unit["name"]}: existing capacity differs')
        for seat, name in zip(unit['seats'], names):
            if name:
                seat.update(status='filled', holder=name, source_url=SOURCE,
                            source_checked_at=checked_at)
            else:
                seat['status'] = 'unknown'
                seat.pop('holder', None)
                seat.pop('source_url', None)
                seat.pop('source_checked_at', None)
    counts = {status: sum(seat['status'] == status for unit in data['precincts']
                          for seat in unit['seats'])
              for status in ('filled', 'empty', 'empty_no_filer', 'unknown')}
    data['totals'] = {'precincts': len(data['precincts']), 'seats': len(data['precincts']) * 2,
                      **counts}
    data['checked_at'] = checked_at
    data['as_of'] = source_date.isoformat()
    data['method'] = 'roster'
    data['sources'] = [source for source in data['sources'] if source['url'] != SOURCE]
    data['sources'].append({
        'url': SOURCE,
        'title': f'Mercer County Clerk Republican County Committee workbook, dated {source_date.isoformat()}; two rows per district',
        'type': 'roster', 'as_of': source_date.isoformat(),
        'checked_at': checked_at, 'sha256': hashlib.sha256(raw).hexdigest(),
    })
    data['coverage'] = 'full'
    data['coverage_note'] = ('The dated county clerk roster lists two positions in each of 249 districts. '
                             'Only named entries are filled; blank rows remain unknown.')
    data['notes'] = ('Mercer County Clerk workbook dated ' + source_date.isoformat() +
                     ' lists current Republican county committee members for 249 districts, including '
                     'six West Windsor districts beyond the 2024 election inventory. Named rows are '
                     'filled; blank rows do not establish a vacancy and remain unknown. Municipality '
                     'chair rows are excluded from district seat counts. The 2024 primary results '
                     'remain as historical election evidence; later appointments and changes are '
                     'reflected only where the clerk roster names members. No addresses are stored.')
    print(f'{len(roster)} districts, {data["totals"]["seats"]} seats, '
          f'{counts["filled"]} named, {counts["unknown"]} unknown, '
          f'{len(new)} new districts; source {source_date.isoformat()}')
    if write:
        COUNTY.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
        print('Wrote county file; rebuild NJ aggregate with build-state-committee.py nj')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path)
    parser.add_argument('--checked-at', required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    date.fromisoformat(args.checked_at)
    refresh(args.workbook, args.checked_at, args.write)


if __name__ == '__main__':
    main()
