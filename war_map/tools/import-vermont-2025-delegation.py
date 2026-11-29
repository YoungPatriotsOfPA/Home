#!/usr/bin/env python3
"""Import VTGOP's published 2025 town delegation capacities, not occupants.

On https://vtgop.org/reorg/ open "CHECK STATUS of 2025 Caucus Results",
choose the public Airtable view's More options > Download CSV, then run:

  python3 -I war_map/tools/import-vermont-2025-delegation.py /path/to/PUBLIC-Results.csv
  python3 -I war_map/tools/import-vermont-2025-delegation.py /path/to/PUBLIC-Results.csv --write

The pinned CSV has 146 completed town records. Its "Max Delegation Size
(inc Chair)" is an authorized county-committee delegation capacity under
VTGOP Rule 13, not a count of members elected or currently serving. Towns
without a row retain only the statutory two-delegate minimum. A changed
export must be reviewed before updating the pinned hash or row assertions.
"""

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_URL = 'https://airtable.com/app6qGaoCvvrdli4i/shrJ8hgfxqLHNlMjG'
RULE_URL = 'https://vtgop.org/party-rules/'
GOVERNOR_URL = 'https://electionarchive.vermont.gov/contest/160972'
CHECKED_AT = '2026-11-28'
SHA256 = '31790424935ff09b7a08fb32b3a12c95b72a1503b6828c7dc081b60b7cdc589c'
EXPECTED_ROWS = 146
EXPECTED_CAPACITY = 1164
COUNTY_SLUG = {'Grand Isle': 'grand-isle'}
# These six current town-chair seats are already documented as filled in
# separate town-committee units. Do not add a second chair seat for them.
CHAIRS_ALREADY_LISTED = {
    ('Bennington', 'ARLINGTON'), ('Bennington', 'BENNINGTON'),
    ('Bennington', 'MANCHESTER'), ('Bennington', 'READSBORO'),
    ('Chittenden', 'BURLINGTON'), ('Chittenden', 'ESSEX TOWN'),
}
# The party table reports 29 for Rutland City, while Rule 13 and the official
# 2024 town vote give 22. Preserve the reported value in the source note but
# count only the 22 positions independently supported by the party's rule.
RULE_SUPPORTED_LIMIT = {('Rutland', 'RUTLAND CITY'): 22}


def normalized(name):
    name = name.lower().replace('saint ', 'st ').replace('so. ', 'south ')
    return re.sub(r'[^a-z]', '', name)


def town_key(label):
    label = label.strip()
    kind = None
    for suffix in (' CITY', ' TOWN'):
        if label.upper().endswith(suffix):
            label, kind = label[:-len(suffix)], suffix.strip().lower()
            break
    return normalized(label), kind


def matching_caucus(units, label):
    name, kind = town_key(label)
    choices = []
    for unit in units:
        match = re.fullmatch(r'(.+) (town|city) caucus', unit['name'], re.I)
        if match and normalized(match[1]) == name and (kind is None or match[2].lower() == kind):
            choices.append(unit)
    assert len(choices) == 1, f'{label}: expected one town/city caucus, found {[u["name"] for u in choices]}'
    return choices[0]


def load_rows(path):
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SHA256, 'Public Airtable CSV changed; review the new edition'
    rows = list(csv.DictReader(raw.decode('utf-8-sig').splitlines()))
    assert len(rows) == EXPECTED_ROWS
    assert set(rows[0]) == {'Town Name', 'Town', 'Max Delegation Size (inc Chair)',
                            'Report Submitted on:', 'Status:', 'County', 'Gained', 'Lost'}
    assert all(row['Status:'] == 'Completed!' for row in rows)
    assert len({(row['County'], row['Town Name']) for row in rows}) == len(rows)
    assert sum(int(row['Max Delegation Size (inc Chair)']) for row in rows) == EXPECTED_CAPACITY
    assert next(row for row in rows if row['Town Name'] == 'RUTLAND CITY')['Max Delegation Size (inc Chair)'] == '29'
    return rows


def update_county(path, rows, write):
    data = json.loads(path.read_text())
    county = data['county'].removesuffix(' County')
    source_date = max(datetime.strptime(row['Report Submitted on:'], '%m/%d/%Y %I:%M%p').date().isoformat()
                      for row in rows)
    source = {'url': SOURCE_URL,
              'title': f'VTGOP public 2025 caucus-results table: max county delegation including town chair for {len(rows)} completed {county} municipalities; CSV edition SHA-256 {SHA256}',
              'type': 'district_allocation', 'as_of': source_date}
    if not any(item['url'] == SOURCE_URL for item in data['sources']):
        data['sources'].append(source)
    else:
        assert source in data['sources'], f'{county}: review changed source metadata'
    rule = {'url': RULE_URL,
            'title': 'VTGOP rules updated August 16, 2025, Rule 13: town chair joins county committee, plus two delegates and additional delegates based on Republican governor votes',
            'type': 'rules', 'as_of': '2025-08-16'}
    if not any(item['url'] == RULE_URL for item in data['sources']):
        data['sources'].append(rule)
    added = 0
    for row in rows:
        unit = matching_caucus(data['precincts'], row['Town Name'])
        reported_max = int(row['Max Delegation Size (inc Chair)'])
        max_size = RULE_SUPPORTED_LIMIT.get((county, row['Town Name']), reported_max)
        assert max_size <= reported_max
        row_date = datetime.strptime(row['Report Submitted on:'], '%m/%d/%Y %I:%M%p').date().isoformat()
        assert max_size >= 3
        listed_chair = (county, row['Town Name']) in CHAIRS_ALREADY_LISTED
        desired = [
            *([] if listed_chair else [{'seat': 'Town chair serving on county committee', 'status': 'unknown'}]),
            *[{'seat': f'County committee delegate {i}', 'status': 'unknown'} for i in range(1, max_size)],
        ]
        previous = unit['seats']
        correcting_rutland = (county, row['Town Name']) in RULE_SUPPORTED_LIMIT and len(previous) == reported_max
        assert len(previous) == 2 or previous == desired or correcting_rutland, f'{county}: {unit["name"]} changed; review before update'
        if len(previous) == 2:
            assert all(seat['status'] == 'unknown' and seat['seat'].startswith('County committee delegate minimum ')
                       for seat in previous), f'{county}: {unit["name"]} has sourced occupant; review before replacement'
        if correcting_rutland:
            assert all(seat['status'] == 'unknown' for seat in previous), f'{county}: {unit["name"]} has sourced occupant; review before correction'
        added += len(desired) - len(previous)
        unit['seats'] = desired
        unit['allocation_source_url'] = SOURCE_URL
        unit['allocation_as_of'] = row_date
    data['totals']['seats'] += added
    data['totals']['unknown'] += added
    detail = (f' VTGOP public 2025 caucus results verify a maximum county-committee delegation '
              f'including the town chair for {len(rows)} completed municipalities in this county; '
              f'the table does not list member names or certify current occupancy. '
              f'Other municipalities still show only their statutory two-delegate minimum. '
              f'Town chairs already listed in separate local committee units are not double-counted.')
    if detail.strip() not in data.get('coverage_note', ''):
        data['coverage_note'] = data.get('coverage_note', '').rstrip() + detail
    if county == 'Rutland':
        vote_source = {'url': GOVERNOR_URL,
                       'title': 'Vermont Secretary of State official 2024 governor town results: Phil Scott 5,838 in Rutland City',
                       'type': 'results', 'as_of': '2024-11-05'}
        if not any(item['url'] == GOVERNOR_URL for item in data['sources']):
            data['sources'].append(vote_source)
        old_caveat = (' The published Rutland City maximum is 29, while a direct application of Rule 13 '
                      'to the official 2024 governor town total yields 22; this discrepancy is unresolved. '
                      'The party-published 29 is retained as a reported maximum, not an inferred election outcome.')
        data['coverage_note'] = data['coverage_note'].replace(old_caveat, '')
        caveat = (' The party table reports a Rutland City maximum of 29, but Rule 13 applied to its '
                  'official 2024 Scott vote of 5,838 supports 22 positions. The seven-position excess '
                  'is unverified and excluded from the counted seat list pending a party explanation.')
        if caveat.strip() not in data['coverage_note']:
            data['coverage_note'] += caveat
    data['checked_at'] = CHECKED_AT
    if write:
        path.write_text(json.dumps(data, indent=2) + '\n')
    return added, data['totals']['seats']


def main(path, write):
    rows = load_rows(path)
    grouped = {}
    for row in rows:
        grouped.setdefault(row['County'], []).append(row)
    assert len(grouped) == 14
    additions = 0
    for county in sorted(grouped):
        slug = COUNTY_SLUG.get(county, county.lower().replace(' ', '-'))
        file = ROOT / 'states' / 'vt' / 'committee' / f'{slug}-county.json'
        added, seats = update_county(file, grouped[county], write)
        additions += added
        print(f'{county}: {len(grouped[county])} published town capacities; {added:+d} positions; {seats} partial positions')
    if write:
        print('Rebuild with python3 -I war_map/tools/build-state-committee.py vt')
    print(f'Total: {len(rows)} rows, {EXPECTED_CAPACITY} party-reported maximum slots; {additions:+d} documented positions (Rutland City excess 7 excluded)')


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != '--write'):
        raise SystemExit('Usage: import-vermont-2025-delegation.py PUBLIC-Results.csv [--write]')
    main(Path(sys.argv[1]), len(sys.argv) == 3)
