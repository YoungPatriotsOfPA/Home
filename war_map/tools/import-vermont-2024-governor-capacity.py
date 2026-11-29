#!/usr/bin/env python3
"""Derive Vermont town delegation capacity from official 2024 governor votes.

Save the Results CSV from https://electionarchive.vermont.gov/contest/160972
and run:

  python3 -I war_map/tools/import-vermont-2024-governor-capacity.py RESULTS.csv
  python3 -I war_map/tools/import-vermont-2024-governor-capacity.py RESULTS.csv --write

The source edition is pinned. Rule 13(b) sets a town chair, two delegates,
plus one delegate per 300 Republican governor votes or major fraction. This
imports authorized capacity only. Occupancy and additions permitted by Rule
13(c) remain unverified, so county inventories remain partial.
"""

import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = 'https://electionarchive.vermont.gov/contest/160972'
SOURCE_SHA256 = 'a83325cca5c41633c1d6c4aff4dd4bda93e176ce13d6caafd34fef9192e0a102'
RULE_URL = 'https://vtgop.org/party-rules/'
CHECKED = '2026-11-28'
PARTY_URL = 'https://airtable.com/app6qGaoCvvrdli4i/shrJ8hgfxqLHNlMjG'

spec = importlib.util.spec_from_file_location(
    'vermont_party_delegation', Path(__file__).with_name('import-vermont-2025-delegation.py'))
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)


def source_rows(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError('Official governor CSV changed; review the new edition')
    rows = list(csv.reader(path.open(encoding='utf-8-sig', newline='')))
    if rows[0][:3] != ['', '', 'Phil Scott'] or rows[1][:3] != ['', '', 'Republican']:
        raise ValueError('Governor CSV header changed')
    if rows[2][:3] != ['State', 'Vermont', '266439']:
        raise ValueError('Governor statewide total changed')
    towns = [(row[1], int(row[2])) for row in rows if row[0] == 'City/Town']
    if len(towns) != 247 or len({name for name, _ in towns}) != 247 or sum(v for _, v in towns) != 266439:
        raise ValueError('Expected 247 distinct towns summing to 266,439 Phil Scott votes')
    if sum(3 + (votes + 150) // 300 for _, votes in towns) != 1634:
        raise ValueError('Rule-based town capacity total changed')
    return towns


def main(path, write):
    towns = source_rows(path)
    county_paths = sorted((ROOT / 'states/vt/committee').glob('*-county.json'))
    counties = {p: json.loads(p.read_text()) for p in county_paths}
    if len(counties) != 14:
        raise ValueError('Expected all 14 county committee files')
    all_units = [unit for data in counties.values() for unit in data['precincts']]
    by_id = {id(unit): (path, unit) for path, data in counties.items() for unit in data['precincts']}
    chair_ids = {id(party.matching_caucus(all_units, label))
                 for _, label in party.CHAIRS_ALREADY_LISTED}
    found = set()
    party_checked = 0
    new_units = 0
    existing_units = 0
    additions = 0
    per_county = {p: 0 for p in county_paths}
    for town, votes in towns:
        unit = party.matching_caucus(all_units, town)
        county_path, _ = by_id[id(unit)]
        if id(unit) in found:
            raise ValueError(f'Duplicate town match: {town}')
        found.add(id(unit))
        max_size = 3 + (votes + 150) // 300
        # Six named chairs were already counted in separate local units.
        listed_chair = id(unit) in chair_ids
        target_size = max_size - int(listed_chair)
        if unit.get('allocation_source_url') == PARTY_URL:
            if len(unit['seats']) != target_size:
                raise ValueError(f'{town}: party-reported size differs from Rule 13 and official votes')
            party_checked += 1
            continue
        if unit.get('allocation_source_url') == SOURCE_URL:
            if len(unit['seats']) != target_size or unit.get('allocation_as_of') != '2024-11-05':
                raise ValueError(f'{town}: previously imported allocation changed')
            existing_units += 1
            continue
        if len(unit['seats']) != 2 or any(s['status'] != 'unknown' or
            not s['seat'].startswith('County committee delegate minimum ') for s in unit['seats']):
            raise ValueError(f'{town}: expected untouched two-delegate minimum')
        if listed_chair:
            raise ValueError(f'{town}: existing named chair is not in party table')
        unit['seats'] = [
            {'seat': 'Town chair serving on county committee', 'status': 'unknown'},
            *[{'seat': f'County committee delegate {i}', 'status': 'unknown'}
              for i in range(1, max_size)],
        ]
        unit['allocation_source_url'] = SOURCE_URL
        unit['allocation_as_of'] = '2024-11-05'
        new_units += 1
        delta = max_size - 2
        additions += delta
        per_county[county_path] += delta
    if len(found) != 247 or party_checked != 146 or new_units + existing_units != 101 or (not existing_units and additions != 275):
        raise ValueError(f'Unexpected town coverage: {len(found)} total, {party_checked} party, {new_units} new, {existing_units} existing, {additions} positions')
    for county_path, data in counties.items():
        source = {'url': SOURCE_URL,
                  'title': 'Vermont Secretary of State official 2024 governor Results CSV: Phil Scott votes by all 247 towns; Rule 13(b) capacity calculation',
                  'type': 'district_allocation', 'as_of': '2024-11-05', 'sha256': SOURCE_SHA256}
        data['sources'] = [s for s in data['sources'] if s['url'] != SOURCE_URL] + [source]
        if not any(s['url'] == RULE_URL for s in data['sources']):
            raise ValueError(f'{county_path.name}: party Rule 13 source missing')
        data['totals']['seats'] += per_county[county_path]
        data['totals']['unknown'] += per_county[county_path]
        data['checked_at'] = CHECKED
        old = 'Other municipalities still show only their statutory two-delegate minimum.'
        new = 'All 2025-cycle town delegation capacities now follow Rule 13(b) and official 2024 governor votes; elected members and any Rule 13(c) additions are unverified.'
        if old not in data['coverage_note'] and new not in data['coverage_note']:
            raise ValueError(f'{county_path.name}: expected previous minimum-capacity note')
        data['coverage_note'] = data['coverage_note'].replace(old, new)
        if write:
            county_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'source': SOURCE_URL, 'source_sha256': SOURCE_SHA256,
                      'towns_verified': len(found), 'party_table_cross_checks': party_checked,
                      'new_town_capacities': new_units, 'existing_imported_towns': existing_units,
                      'new_positions': additions,
                      'rule_based_town_capacity': 1634,
                      'county_membership_complete': False, 'written': write}))


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != '--write'):
        raise SystemExit('Usage: import-vermont-2024-governor-capacity.py RESULTS.csv [--write]')
    main(Path(sys.argv[1]), len(sys.argv) == 3)
