#!/usr/bin/env python3
"""Add Sussex GOP election-district position capacity from the official DE PDF.

Download the Delaware Election District Structure PDF named below, then run
`python3 -I war_map/tools/import-delaware-sussex-ed.py FILE.pdf` to inspect or
add `--write` to update the county file. This establishes positions, not members.
"""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/de/committee/sussex-county.json'
PDF_URL = 'https://elections.delaware.gov/maps/pdfs/DEDistrictStructure_2022_2032_v4.pdf'
PDF_SHA256 = 'f99bdc4ba0c489f25388da9868ec593a48489c13296db7c3e6fd29e9ccf68ec0'
PARTY_URL = 'https://www.sussex.gop/about-sussex-gop'
EXPECTED_RDS = {'04': 12, '14': 11, '20': 13, '35': 13, '36': 11,
                '37': 12, '38': 14, '39': 9, '40': 9, '41': 14}


def district_rows(path):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != PDF_SHA256:
        raise ValueError(f'Unexpected Delaware district PDF hash: {actual}')
    text = subprocess.run(['pdftotext', '-layout', str(path), '-'],
                          check=True, capture_output=True, text=True).stdout
    if '2022 through 2032' not in text or 'Last Updated: 2/13/2024' not in text:
        raise ValueError('District table header or update date changed')
    all_rows = re.findall(r'^\s*SUSSEX\s+(\d{2}-\d{2,3})\s+(\d{2})\b', text, re.M)
    special = {district for district, _ in all_rows if len(district) == 6}
    if len(all_rows) != 120 or special != {'41-161', '41-172'}:
        raise ValueError(f'Expected 118 ordinary and two footnoted special entries, got {len(all_rows)} and {special}')
    rows = [(district, rd) for district, rd in all_rows if len(district) == 5]
    if len(rows) != 118 or len({district for district, _ in rows}) != 118:
        raise ValueError(f'Expected 118 distinct ordinary Sussex election districts, got {len(rows)}')
    counts = Counter(rd for _, rd in rows)
    if dict(counts) != EXPECTED_RDS or any(district[:2] != rd for district, rd in rows):
        raise ValueError(f'Sussex representative districts changed: {counts}')
    return sorted(district for district, _ in rows)


def build(path):
    districts = district_rows(path)
    doc = json.loads(COUNTY.read_text())
    leaders = [p for p in doc['precincts'] if p['name'].startswith('Representative District ')]
    if len(leaders) != 10 or sum(len(p['seats']) for p in leaders) != 20:
        raise ValueError('Expected ten current representative-district leadership units')
    doc['precincts'] = leaders + [
        {'name': f'Election District {district}', 'seats': [
            {'seat': 'Committeeperson 1', 'status': 'unknown'},
            {'seat': 'Committeeperson 2', 'status': 'unknown'}]}
        for district in districts
    ]
    doc['method'] = 'seat_allocation'
    doc['checked_at'] = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    doc['sources'] = [s for s in doc['sources'] if s['url'] != PDF_URL] + [{
        'url': PDF_URL,
        'title': 'Delaware Department of Elections, district structure in use for 2022 primary through 2030 general; 118 ordinary Sussex election districts and two footnoted special entries',
        'type': 'rules', 'as_of': '2024-02-13', 'sha256': PDF_SHA256,
    }]
    if not any(s['url'] == PARTY_URL and s['type'] == 'roster' for s in doc['sources']):
        raise ValueError('Current Sussex GOP leadership roster source is missing')
    for source in doc['sources']:
        if source['url'] == PARTY_URL and source['type'] == 'roster':
            source['title'] = 'Sussex GOP district leadership roster and rule of two Election District Committeeperson positions per election district'
    doc['totals'] = {'precincts': 128, 'seats': 256, 'filled': 12,
                     'empty': 8, 'empty_no_filer': 0, 'unknown': 236}
    doc['coverage'] = 'partial'
    doc['coverage_note'] = (
        'The party lists two committeeperson positions per election district, and the state lists 118 ordinary Sussex election districts: 236 EDC positions with occupancy unknown. '
        'Two footnoted special entries in the state table are excluded pending confirmation that they have party EDC positions. '
        'Ten district chair and ten vice-chair positions are separately sourced (12 filled, eight labeled Vacant at the party page check date). '
        'Other board roles and whether an EDC also holds a leadership role are not reconciled; this is not a complete distinct-member count or current county vacancy count.'
    )
    doc['notes'] = (
        'The state election-district table is dated February 13, 2024 and states it is in use through the 2030 general election. '
        'The Sussex GOP describes two Election District Committeepersons per ED. No published 2026 EDC roster or selection result was found, so all 236 ordinary EDC position statuses are unknown. '
        'The separately listed RDC/VRDC statuses come from the Sussex GOP page checked November 28, 2026. Party leadership and EDC positions may be held by the same people.'
    )
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc = build(args.pdf)
    print(json.dumps(doc['totals'], indent=2))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2) + '\n')


if __name__ == '__main__':
    main()
