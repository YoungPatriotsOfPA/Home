#!/usr/bin/env python3
"""Import seven county-contained RI 2026 Republican House district committees.

The pinned Secretary of State workbook explicitly marks the named candidates
as qualified primary winners. Districts 6 and 34 have only unqualified
applicants, so their authorized seats remain occupancy-unknown. Statutory
capacities come from R.I. Gen. Laws § 17-12-7 and the municipality splits from
§ 22-2-2. Cross-county districts, including Senate 34, are excluded.

Usage:
  python3 war_map/tools/import-ri-house-district-committees.py --file Candidates.xlsx --checked-at 2026-11-28
  python3 war_map/tools/import-ri-house-district-committees.py --file Candidates.xlsx --checked-at 2026-11-28 --write
"""

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
WORKBOOK_URL = 'https://vote.sos.ri.gov/Forms/elections/Reports/Candidates.xlsx'
WORKBOOK_SHA = 'a843550e1d5130bb8298ec6d226f57d63008f3b77d1500750397456a0e445b80'
LAW_URL = 'https://webserver.rilegislature.gov/Statutes/TITLE17/17-12/17-12-7.htm'
GEO_URL = 'https://www.rilegislature.gov/pressrelease/PDF_Docs/2026%20Elected%20Officials%20List.pdf'
BOUNDARY_URL = 'https://webserver.rilegislature.gov/Statutes/TITLE22/22-2/22-2-2.htm'
WORKBOOK_TITLE = ('Rhode Island Secretary of State 2026 Candidates workbook, checked November 28, 2026; '
                  'qualified Republican House district winners marked W.P=Yes; Districts 6 and 34 have no qualified applicant. Workbook internal metadata '
                  'says modified July 30, 2026; that is not treated as an election or certification date')
DISTRICTS = {
    6: ('Providence', ('Providence', 'North Providence'), 5, 0),
    15: ('Providence', ('Cranston',), 3, 3),
    21: ('Kent', ('Warwick',), 3, 3),
    # The current § 22-2-2 boundary text contains Coventry and West Warwick;
    # Warwick belongs to adjacent House 26, despite some older descriptions.
    27: ('Kent', ('Coventry', 'West Warwick'), 5, 4),
    33: ('Washington', ('Narragansett', 'South Kingstown'), 5, 4),
    34: ('Washington', ('Narragansett', 'South Kingstown'), 5, 0),
    35: ('Washington', ('South Kingstown',), 3, 3),
}


def read_winners(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != WORKBOOK_SHA:
        raise ValueError(f'SOS workbook SHA-256 changed: {digest}; review before importing')
    workbook = load_workbook(path, read_only=True, data_only=True)
    if workbook.sheetnames != ['CandidateElection']:
        raise ValueError(f'Unexpected workbook sheets: {workbook.sheetnames}')
    rows = iter(workbook.active.values)
    header = next(rows)
    for column, expected in {5: 'ELECTION DATE - NAME', 18: 'PARTY', 19: 'OFFICE',
                             20: 'DIST#', 25: 'QBP', 26: 'ON P.B', 28: 'W.P'}.items():
        if header[column] != expected:
            raise ValueError(f'Unexpected column {column}: {header[column]!r}')
    winners = {district: [] for district in DISTRICTS}
    for row in rows:
        if row[5] != '09/09/2026 - STATEWIDE PRIMARY' or row[18] != 'Republican':
            continue
        if not str(row[19]).startswith('REPRESENTATIVE DISTRICT COMMITTEE VOTE FOR '):
            continue
        try:
            district = int(row[20])
        except (TypeError, ValueError):
            raise ValueError(f'House committee candidate has invalid district: {row[20]!r}') from None
        if district not in DISTRICTS:
            continue
        county, towns, capacity, expected_count = DISTRICTS[district]
        if row[19] != f'REPRESENTATIVE DISTRICT COMMITTEE VOTE FOR {capacity}':
            raise ValueError(f'House {district}: workbook vote-for conflicts with statute/geography')
        if district in (6, 34) and (row[25], row[26], row[28]) == ('No', 'No', None):
            # An unqualified applicant is neither an elected member nor proof
            # that any currently authorized position is vacant.
            continue
        if (row[25], row[26], row[28]) != ('Yes', 'No', 'Yes'):
            raise ValueError(f'House {district}: candidate is not an explicit qualified winner')
        name = ' '.join(str(value).strip() for value in
                        (row[1], row[2], row[0], row[3]) if value).upper()
        winners[district].append(name)
    for district, names in winners.items():
        expected = DISTRICTS[district][3]
        if len(names) != expected or len(set(names)) != expected:
            raise ValueError(f'House {district}: expected {expected} distinct winners, found {names}')
    return winners


def district_row(district, names, checked_at):
    county, towns, capacity, _ = DISTRICTS[district]
    seats = [{'seat': 'Member', 'status': 'filled', 'holder': name,
              'source_url': WORKBOOK_URL, 'source_checked_at': checked_at}
             for name in sorted(names)]
    seats.extend({'seat': 'Member', 'status': 'unknown'} for _ in range(capacity - len(seats)))
    return {'name': f'House District {district} Republican District Committee', 'seats': seats}


def update_county(county, districts, checked_at, write):
    path = ROOT / 'states/ri/committee' / (county.lower() + '-county.json')
    data = json.loads(path.read_text())
    existing = {row['name']: row for row in data['precincts']}
    additions = []
    for district, names in districts:
        row = district_row(district, names, checked_at)
        old = existing.get(row['name'])
        if old:
            old_names = sorted(seat.get('holder') for seat in old['seats'] if seat['status'] == 'filled')
            old_unknown = sum(seat['status'] == 'unknown' for seat in old['seats'])
            if (len(old['seats']) != len(row['seats']) or old_names != sorted(names)
                    or old_unknown != len(row['seats']) - len(names)
                    or any(seat.get('source_url') != WORKBOOK_URL
                           for seat in old['seats'] if seat['status'] == 'filled')):
                raise ValueError(f'House {district}: existing county row differs from official winners')
            continue
        additions.append(row)
    filled = sum(sum(seat['status'] == 'filled' for seat in row['seats']) for row in additions)
    unknown = sum(sum(seat['status'] == 'unknown' for seat in row['seats']) for row in additions)
    print(f'{county}: {len(additions)} new House district committees, {filled} named winners, {unknown} unknown seats')
    if not write or not additions:
        return
    data['precincts'].extend(additions)
    data['totals']['precincts'] += len(additions)
    data['totals']['seats'] += filled + unknown
    data['totals']['filled'] += filled
    data['totals']['unknown'] += unknown
    data['checked_at'] = checked_at
    source_urls = {source['url'] for source in data['sources']}
    new_sources = [
        {'url': WORKBOOK_URL, 'title': WORKBOOK_TITLE, 'type': 'candidate_results_export', 'as_of': checked_at, 'sha256': WORKBOOK_SHA},
        {'url': LAW_URL, 'title': 'R.I. Gen. Laws § 17-12-7: three House committee seats for one-town districts, five for multi-town districts', 'type': 'rules', 'as_of': checked_at},
        {'url': GEO_URL, 'title': 'Rhode Island General Assembly 2025–2026 elected officials list; House district municipality assignments', 'type': 'district_geography', 'as_of': checked_at},
        {'url': BOUNDARY_URL, 'title': 'R.I. Gen. Laws § 22-2-2: enacted House district boundaries; House 27 is Coventry and West Warwick', 'type': 'district_geography', 'as_of': checked_at},
    ]
    data['sources'].extend(source for source in new_sources if source['url'] not in source_urls)
    for source in data['sources']:
        if source['url'] == WORKBOOK_URL:
            source['title'] = WORKBOOK_TITLE
            source['as_of'] = checked_at
    data['coverage'] = 'partial'
    detail = ', '.join(f'{district} ({"/".join(DISTRICTS[district][1])})' for district, _ in districts)
    data['coverage_note'] = data['coverage_note'].rstrip() + f' Added county-contained 2026 Republican House district committees {detail}: {filled} named winners and {unknown} occupancy-unknown authorized seats. District committees are separate from town and ward committees; later appointments are unverified.'
    data['notes'] = data['notes'].rstrip() + ' The pinned SOS workbook explicitly marks named district committee winners W.P=Yes; its unqualified District 6 and 34 applicants are not counted as members or as vacancy proof. R.I. Gen. Laws § 17-12-7 supplies three or five seats depending on whether a House district lies in one or multiple municipalities. Unlisted seats are occupancy-unknown, not asserted vacant.'
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--file', required=True, type=Path)
    parser.add_argument('--checked-at', required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    try:
        checked = date.fromisoformat(args.checked_at)
    except ValueError:
        parser.error('--checked-at must be a real YYYY-MM-DD date')
    if checked.isoformat() != args.checked_at or checked > date.today() or checked < date(2026, 7, 30):
        parser.error('--checked-at must be YYYY-MM-DD between workbook publication and today')
    winners = read_winners(args.file)
    for county in ('Providence', 'Kent', 'Washington'):
        update_county(county, [(d, winners[d]) for d in DISTRICTS if DISTRICTS[d][0] == county],
                      args.checked_at, args.write)


if __name__ == '__main__':
    main()
