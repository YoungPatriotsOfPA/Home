#!/usr/bin/env python3
"""Rebuild Gloucester NJ's Republican county committee seats from its result CSVs.

Export the 2025 Republican County Committee search from the county-hosted
election database, then run:

    python3 -I war_map/tools/import-gloucester-nj-committee.py \
      --search-csv /path/to/search.csv --contest-dir /path/to/contest-csvs --write

The search is https://electionhistory.gloucestercountynj.gov/search?gf=e&e[0]=19&bq=false&coff[0].i=586
Each contest CSV is available at
https://gloucesternj.elstats3.civera.com/api/download_contest/ID_table.csv?split_party=false
Use --fetch to download missing contest CSVs into --contest-dir. Run without
--write first for a validation-only review. Candidate names are used to compare
votes but never stored in the published county JSON.
"""

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'states/nj/committee/gloucester-county.json'
SEARCH_URL = 'https://electionhistory.gloucestercountynj.gov/search?gf=e&e[0]=19&bq=false&coff[0].i=586'
API = 'https://gloucesternj.elstats3.civera.com/api/download_contest/{}_table.csv?split_party=false'
SPECIAL = {'No Petition Filed', 'Write-In', 'Total Votes Cast', 'Undervotes', 'Overvotes', 'Total Ballots Cast'}


def table_for(contest_id, folder, fetch):
    path = folder / f'{contest_id}.csv'
    if not path.exists():
        if not fetch:
            raise ValueError(f'Missing {path}; use --fetch to download it')
        with urlopen(Request(API.format(contest_id), headers={'User-Agent': 'Mozilla/5.0'}), timeout=20) as response:
            path.write_bytes(response.read())
    rows = list(csv.reader(path.open(newline='')))
    if len(rows) < 4 or len(rows[0]) != len(rows[1]):
        raise ValueError(f'Malformed contest CSV {path}')
    county_rows = [r for r in rows[2:] if r and r[0] == 'County Committee District']
    if len(county_rows) != 1 or len(county_rows[0]) != len(rows[0]):
        raise ValueError(f'Missing unique county committee total in {path}')
    return path, rows[0], rows[1], county_rows[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--search-csv', required=True, type=Path)
    ap.add_argument('--contest-dir', required=True, type=Path)
    ap.add_argument('--fetch', action='store_true')
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()
    args.contest_dir.mkdir(parents=True, exist_ok=True)
    search = list(csv.DictReader(args.search_csv.open(newline='')))
    contests = {}
    for row in search:
        if (row['election_id'], row['election_date'][:10], row['election_type'], row['primary_party'],
                row['office_id'], row['office_name']) != (
                '19', '2025-06-10', 'Primary', 'Republican', '586', 'County Committee'):
            raise ValueError(f'Unexpected search row: {row["contest_id"]}')
        if row['number_seats'] not in ('1', '2'):
            raise ValueError(f'Unexpected vote-for count in {row["contest_id"]}')
        prior = contests.setdefault(row['contest_id'], row['district_name'])
        if prior != row['district_name']:
            raise ValueError(f'District mismatch for {row["contest_id"]}')
    if len(contests) != 229 or len(set(contests.values())) != 229:
        raise ValueError(f'Expected 229 distinct contests and districts, got {len(contests)}')
    anomalous = {row['contest_id'] for row in search if row['number_seats'] == '1'}
    if anomalous != {'1623', '1642'}:
        raise ValueError(f'Unexpected vote-for-one contests: {sorted(anomalous)}')

    precincts = []
    hashes = hashlib.sha256()
    ambiguous = []
    for cid, district in sorted(contests.items(), key=lambda item: item[1]):
        path, header, parties, values = table_for(cid, args.contest_dir, args.fetch)
        if values[1] != district or header[:2] != ['', ''] or header[-3:] not in (
                ['Undervotes', 'Overvotes', 'Total Ballots Cast'],
                ['Total Votes Cast', 'Undervotes', 'Total Ballots Cast']):
            raise ValueError(f'Unexpected district or table columns in {path}')
        if 'Write-In' not in header:
            raise ValueError(f'Missing write-in total in {path}')
        cols = {name: [] for name in SPECIAL}
        candidates = []
        for i, name in enumerate(header[2:], 2):
            if not values[i].isdigit():
                raise ValueError(f'Non-numeric total in {path}: {name}={values[i]}')
            votes = int(values[i])
            if name in SPECIAL:
                cols[name].append(votes)
            else:
                if parties[i] != 'Republican':
                    raise ValueError(f'Unexpected candidate party in {path}')
                candidates.append((name, votes))
        if len(cols['Write-In']) != 1 or len(cols['Total Votes Cast']) != 1:
            raise ValueError(f'Duplicate or missing total in {path}')
        no_filer = len(cols['No Petition Filed'])
        if no_filer > 2 or len(candidates) + no_filer < 2:
            raise ValueError(f'Unbalanced ballot positions in {path}')
        if sum(v for _, v in candidates) + cols['Write-In'][0] != cols['Total Votes Cast'][0]:
            raise ValueError(f'Vote arithmetic mismatch in {path}')
        if cols['Total Votes Cast'][0] + cols['Undervotes'][0] + sum(cols['Overvotes']) != cols['Total Ballots Cast'][0]:
            raise ValueError(f'Ballot arithmetic mismatch in {path}')
        votes = sorted((v for _, v in candidates), reverse=True)
        # One top candidate is guaranteed a seat only when above every other
        # ballot candidate and even the combined write-in total. A second
        # candidate needs sex-specific certification; names never establish it.
        filled = int(cid not in anomalous and bool(votes) and votes[0] > 0 and votes[0] > cols['Write-In'][0]
                     and (len(votes) == 1 or votes[0] > votes[1]))
        if not filled and candidates:
            ambiguous.append((cid, district))
        statuses = ['filled'] * filled + ['empty_no_filer'] * no_filer
        statuses += ['unknown'] * (2 - len(statuses))
        if len(statuses) != 2:
            raise ValueError(f'Too many statuses in {path}')
        precincts.append({'name': district,
                          'source_url': f'https://electionhistory.gloucestercountynj.gov/contest/{cid}',
                          'seats': [
            {'seat': f'Member {i}', 'status': status} for i, status in enumerate(statuses, 1)]})
        hashes.update(cid.encode() + b'\0' + hashlib.sha256(path.read_bytes()).digest())

    old = json.loads(OUT.read_text())
    if old['totals']['precincts'] != 229 or old['totals']['seats'] != 458:
        raise ValueError('Existing Gloucester inventory changed unexpectedly')
    all_statuses = [s['status'] for p in precincts for s in p['seats']]
    totals = {'precincts': 229, 'seats': 458, **{
        k: all_statuses.count(k) for k in ('filled', 'empty', 'empty_no_filer', 'unknown')}}
    if totals['empty_no_filer'] != 205:
        raise ValueError('No-petition total does not match independent official candidate list')
    old.update({
        'checked_at': datetime.now(ZoneInfo('America/New_York')).date().isoformat(),
        'method': 'election_results',
        'as_of': '2025-06-10',
        'sources': [s for s in old['sources'] if s['url'] != SEARCH_URL] + [{
            'url': SEARCH_URL,
            'title': 'Gloucester County-hosted Elections Database, all 229 Republican county committee contests from June 10, 2025 primary; each contest table exported to CSV',
            'type': 'results', 'as_of': '2025-06-10',
            'search_csv_sha256': hashlib.sha256(args.search_csv.read_bytes()).hexdigest(),
            'contest_csv_sha256': hashes.hexdigest(),
        }],
        'precincts': precincts,
        'totals': totals,
        'notes': ('The county-hosted election database reports all 229 Republican county committee Vote for 2 contests. '
                  'One highest-vote ballot candidate is counted filled only when strictly above every other ballot candidate '
                  'and the combined write-in total. Without sex-specific certification, the second ballot candidate is unknown. '
                  'No Petition Filed describes the 2025 ballot, not current vacancy; appointments after the primary are unverified. '
                  'District names follow the results database, which labels Monroe wards differently from the earlier candidate list. '
                  'The database labels East Greenwich Township 6 and Franklin Township 5 Vote for 1 while the county candidate list and state rule indicate two committee positions; both seats remain unknown pending the original ballot or certification. '
                  f'{len(ambiguous)} contests with ballot candidates have no safely established winner.'),
    })
    print(json.dumps({'totals': totals, 'ambiguous': ambiguous[:12], 'ambiguous_count': len(ambiguous)}, indent=1))
    if args.write:
        OUT.write_text(json.dumps(old, indent=1) + '\n')


if __name__ == '__main__':
    main()
