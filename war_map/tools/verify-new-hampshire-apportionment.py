#!/usr/bin/env python3
"""Verify New Hampshire's 2025–26 county/city committee apportionment.

Save https://nh.gop/organizational-statement/ as HTML, then run:

  python3 -I war_map/tools/verify-new-hampshire-apportionment.py REPORT.html

The source edition is pinned. After the next convention, review and update the
allocation, source digest and county files together. This does not certify
member occupancy or assign the 38 statewide ex-officio positions to counties.
"""

import argparse
import hashlib
from html import unescape
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = 'https://nh.gop/organizational-statement/'
SOURCE_SHA256 = '57f6454e2b4542111f3383aa9a77d6edc690e81474f216dbc63152e740caac96'

UNITS = {
    'Belknap County': ('belknap-county', 'Belknap County Committee', 26),
    'Carroll County': ('carroll-county', 'Carroll County Committee', 23),
    'Cheshire County': ('cheshire-county', 'Cheshire County Committee', 30),
    'Coos County': ('coos-county', 'Coos County Committee', 17),
    'Grafton County': ('grafton-county', 'Grafton County Committee', 34),
    'Hillsborough County': ('hillsborough-county', 'Hillsborough County Committee', 71),
    'City of Manchester': ('hillsborough-county', 'Manchester City Committee', 33),
    'City of Nashua': ('hillsborough-county', 'Nashua City Committee', 27),
    'Merrimack County': ('merrimack-county', 'Merrimack County Committee', 40),
    'City of Concord': ('merrimack-county', 'Concord City Committee', 13),
    'Rockingham County': ('rockingham-county', 'Rockingham County Committee', 89),
    'Town of Derry': ('rockingham-county', 'Derry Town Committee', 10),
    'Strafford County': ('strafford-county', 'Strafford County Committee', 46),
    'Sullivan County': ('sullivan-county', 'Sullivan County Committee', 21),
}


def cell_text(raw):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', raw))).strip()


def source_units(page):
    match = re.search(r'<figure class="wp-block-table"><table[^>]*>(.*?)</table>',
                      page, flags=re.S)
    if not match:
        raise ValueError('NH GOP authorized-membership table missing')
    result = {}
    rows = re.findall(r'<tr[^>]*>(.*?)</tr>', match.group(1), flags=re.S)
    for raw in rows:
        cells = [cell_text(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', raw, flags=re.S)]
        if len(cells) >= 2 and cells[0] in UNITS:
            if cells[0] in result or not cells[1].isdigit():
                raise ValueError(f'Duplicate or invalid source row: {cells[:2]}')
            result[cells[0]] = int(cells[1])
    if set(result) != set(UNITS):
        raise ValueError(f'Unexpected source units: missing {set(UNITS)-set(result)}, extra {set(result)-set(UNITS)}')
    if sum(result.values()) != 480 or 'Total Ex-Officio' not in cell_text(match.group(1)) or '38' not in cell_text(match.group(1)):
        raise ValueError('Source totals changed; review new organization report')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report_html', type=Path)
    args = parser.parse_args()
    raw = args.report_html.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f'Unexpected organization report SHA-256: {digest}')
    page = raw.decode('utf-8')
    if 'Submitted this 13th day of April 2024' not in cell_text(page):
        raise ValueError('2024 report edition marker missing')
    allocations = source_units(page)
    for source_name, (county_slug, unit_name, expected) in UNITS.items():
        if allocations[source_name] != expected:
            raise ValueError(f'{source_name}: source allocation changed to {allocations[source_name]}')
        county = json.loads((ROOT / 'states/nh/committee' / f'{county_slug}.json').read_text())
        units = [p for p in county['precincts'] if p['name'] == unit_name]
        if len(units) != 1 or len(units[0]['seats']) != expected:
            raise ValueError(f'{county_slug}: {unit_name} does not match {expected} source positions')
    print(json.dumps({'source': SOURCE_URL, 'source_as_of': '2024-04-13',
                      'checked_at': '2026-11-28',
                      'verified_units': len(UNITS), 'apportioned_positions': 480,
                      'statewide_ex_officio_unassigned': 38,
                      'county_coverage_certified': False}))


if __name__ == '__main__':
    main()
