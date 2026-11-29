#!/usr/bin/env python3
"""Check Maryland Republican committee inventories with fixed statutory sizes.

Source: Md. Election Law § 4-203, 2026 edition:
https://mgaleg.maryland.gov/2026RS/Statute_Web/gel/4-203.pdf
Prince George's statutory target is qualified by "to the extent practicable";
the county party independently confirms a 16-member capacity and the county
board lists all eight filing districts for the 2026 election.
"""

import json
from pathlib import Path


FOLDER = Path(__file__).resolve().parents[1] / 'states/md/committee'


def load(slug):
    return json.loads((FOLDER / f'{slug}.json').read_text())


def check_fixed(slug, expected):
    county = load(slug)
    units = {unit['name']: len(unit['seats']) for unit in county['precincts']}
    if county['coverage'] != 'full' or units != expected:
        raise ValueError(f'{slug}: expected full statutory allocation {expected}, got {units}')
    if county['totals']['seats'] != sum(expected.values()):
        raise ValueError(f'{slug}: total does not match statutory allocation')


def main():
    check_fixed('anne-arundel-county', {'At large': 1, **{f'District {n}': 2 for n in range(1, 8)}})
    check_fixed('baltimore-city', {f'District {n}': 2 for n in range(1, 15)})
    check_fixed('baltimore-county', {f'District {n}': 3 for n in range(1, 10)})
    check_fixed('carroll-county', {'Countywide': 9})
    check_fixed('prince-george-s-county', {f'District {n}': 2 for n in (21, 22, 23, 24, 25, 26, 27, 47)})
    print('Maryland: 5 Republican allocations checked, including the party-confirmed Prince George\'s capacity')


if __name__ == '__main__':
    main()
