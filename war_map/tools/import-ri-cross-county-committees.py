#!/usr/bin/env python3
"""Verify the pinned 2026 RI SOS workbook and record cross-county district winners.

Usage: python3 war_map/tools/import-ri-cross-county-committees.py --file Candidates.xlsx --checked-at YYYY-MM-DD [--write]
"""
import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/ri/committee.json'
WORKBOOK_URL = 'https://vote.sos.ri.gov/Forms/elections/Reports/Candidates.xlsx'
WORKBOOK_SHA = 'a843550e1d5130bb8298ec6d226f57d63008f3b77d1500750397456a0e445b80'
LAW_URL = 'https://webserver.rilegislature.gov/Statutes/TITLE17/17-12/17-12-7.htm'
BOUNDARY_URL = 'https://webserver.rilegislature.gov/Statutes/TITLE22/22-1/22-1-2.htm'
COUNTY_URL = 'https://planning.ri.gov/sites/g/files/xkgbur826/files/2025-09/_Main%20LRTP%20Document.pdf'
WINNERS = {'KIM M COULTER', 'DIANE BAMPTON ALLEN', 'JASMIN ROY', 'PAUL H MICHAUD'}


def read_winners(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != WORKBOOK_SHA:
        raise ValueError(f'SOS workbook SHA-256 changed: {digest}; review the new edition first')
    workbook = load_workbook(path, read_only=True, data_only=True)
    if workbook.sheetnames != ['CandidateElection']:
        raise ValueError(f'Unexpected workbook sheets: {workbook.sheetnames}')
    rows = iter(workbook.active.values)
    header = next(rows)
    for column, expected in {5: 'ELECTION DATE - NAME', 18: 'PARTY', 19: 'OFFICE',
                             20: 'DIST#', 25: 'QBP', 26: 'ON P.B', 28: 'W.P'}.items():
        if header[column] != expected:
            raise ValueError(f'Unexpected column {column}: {header[column]!r}')
    winners = []
    for row in rows:
        if row[5] != '09/09/2026 - STATEWIDE PRIMARY' or row[18] != 'Republican':
            continue
        if row[19] != 'SENATE DISTRICT COMMITTEE VOTE FOR 7' or str(row[20]).zfill(2) != '34':
            continue
        if (row[25], row[26], row[28]) != ('Yes', 'No', 'Yes'):
            raise ValueError(f'Senate 34 candidate lacks explicit qualified winner flags: {row[0]}')
        winners.append(' '.join(str(value).strip() for value in
                                (row[1], row[2], row[0], row[3]) if value).upper())
    if len(winners) != 4 or set(winners) != WINNERS:
        raise ValueError(f'Senate 34 winners changed: {winners}')
    return sorted(winners)


def record(winners, checked_at):
    seats = [{'seat': 'Member', 'status': 'filled', 'holder': name,
              'source_url': WORKBOOK_URL, 'source_checked_at': checked_at} for name in winners]
    seats += [{'seat': 'Member', 'status': 'unknown'} for _ in range(7 - len(seats))]
    return {
        'checked_at': checked_at,
        'coverage': 'partial',
        'election': 'September 9, 2026 Rhode Island statewide primary',
        'as_of': '2026-09-09',
        'sources': [
            {'url': WORKBOOK_URL, 'title': 'Rhode Island Secretary of State 2026 Candidates workbook; QBP=Yes, ON P.B=No, W.P=Yes rows; pinned SHA-256', 'type': 'candidate_results_export', 'as_of': checked_at, 'sha256': WORKBOOK_SHA},
            {'url': LAW_URL, 'title': 'R.I. Gen. Laws § 17-12-7: seven Senate district committee seats across multiple municipalities', 'type': 'rules', 'as_of': checked_at},
            {'url': BOUNDARY_URL, 'title': 'R.I. Gen. Laws § 22-1-2: enacted Senate District 34 municipalities', 'type': 'district_geography', 'as_of': checked_at},
            {'url': COUNTY_URL, 'title': 'Rhode Island Statewide Planning: Kent and Washington County municipality list', 'type': 'county_geography', 'as_of': checked_at},
        ],
        'districts': [{
            'name': 'Senate District 34 Republican District Committee',
            'counties': ['Kent County', 'Washington County'],
            'municipalities': ['Charlestown (part)', 'Exeter', 'Hopkinton', 'Richmond', 'West Greenwich (part)'],
            'seats': seats,
        }],
        'totals': {'districts': 1, 'seats': 7, 'filled': 4, 'empty': 0, 'empty_no_filer': 0, 'unknown': 3},
        'notes': 'This state-level district committee crosses county lines and is excluded from all county and statewide complete-county totals. Four qualified 2026 primary winners are named. Three authorized seats have unknown current occupants; later appointments are unverified. Workbook internal modification metadata is not treated as the winner certification date.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--file', required=True, type=Path)
    parser.add_argument('--checked-at', required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    try:
        checked = date.fromisoformat(args.checked_at)
    except ValueError:
        parser.error('--checked-at must be a real ISO date')
    if checked.isoformat() != args.checked_at or checked > date.today():
        parser.error('--checked-at must be a real YYYY-MM-DD date no later than today')
    try:
        proposed = record(read_winners(args.file), args.checked_at)
        data = json.loads(TARGET.read_text())
        old = data.get('cross_county')
        if old:
            old_names = [s.get('holder') for d in old['districts'] for s in d['seats'] if s['status'] == 'filled']
            if sorted(old_names) != sorted(WINNERS) or old['totals']['seats'] != 7 or old['totals']['unknown'] != 3:
                raise ValueError('Existing cross-county record differs from pinned source; review before replacing')
        print('RI Senate 34: 7 statutory seats, 4 named primary winners, 3 current occupants unknown; excluded from county totals')
        if args.write:
            data['cross_county'] = proposed
            # Match build-state-committee.py serialization so a rebuild is byte-stable.
            TARGET.write_text(json.dumps(data, indent=1))
            print(f'Updated {TARGET}')
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
