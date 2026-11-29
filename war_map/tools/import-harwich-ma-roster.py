#!/usr/bin/env python3
"""Verify four current Harwich RTC officers against the 2024 official return.

Usage: python3 -I war_map/tools/import-harwich-ma-roster.py ABOUT.html RESULTS.pdf
Save the current party About page and the town clerk's official Republican
presidential-primary return from the URLs below before running. The remaining
Harwich seats stay unknown; a 2024 vote alone is not current membership.
"""

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ma/committee/barnstable-county.json'
ROSTER_URL = 'https://harwichrtc.com/about/'
RESULTS_URL = 'https://content.civicplus.com/api/assets/381d7c42-5b76-44b5-b0dd-5e6570dfd42c'
ROSTER_SHA = '6282981c63f5cbef4e6d87eac73b765567c3345b1b0cc175b1d103f79cac3026'
RESULTS_SHA = 'e771645d7f9a4db89485b86467c00d64aad440ca4e7bcae1dcc439981accd817'
CHECKED = '2026-11-28'


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def pinned(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'Source changed: {path}; review before refreshing')
    return data


def build(about, results):
    parser = VisibleText()
    parser.feed(pinned(about, ROSTER_SHA).decode('utf-8', errors='replace'))
    roster = ' '.join(' '.join(parser.parts).split())
    pinned(results, RESULTS_SHA)
    result = subprocess.check_output(['pdftotext', '-layout', str(results), '-'], text=True)
    if '2024 Presidential Primary Election - Republican Official Results' not in result or 'Harwich, MA' not in result:
        raise ValueError('Harwich official return header not found')
    if not re.search(r'TOWN COMMITTEE\s*\n', result):
        raise ValueError('Town committee contest not found')
    people = [
        ('Chairman', 'Peter Hughes', 'Peter Stephen Hughes', 26),
        ('Vice Chair', 'Steven Tribastone', 'Steven Tribastone', 17),
        ('Secretary', 'Pat Switchenko', 'Patricia Teresa Switchenko', 21),
        ('Treasurer', 'Mary Ann Pina', 'Maryann E. Pina', 19),
    ]
    for role, current_name, ballot_name, votes in people:
        if not re.search(rf'{re.escape(role)}\s+[—–-]\s+{re.escape(current_name)}', roster):
            raise ValueError(f'Current party page missing {role}: {current_name}')
        if not re.search(rf'^{re.escape(ballot_name)} \(Write In\).*?\s{votes}\s*$', result, re.M):
            raise ValueError(f'Official return missing {ballot_name} with {votes} votes')
        if votes < 5:
            raise ValueError(f'Write-in vote threshold not met: {ballot_name}')
    doc = json.loads(COUNTY.read_text())
    unit = next((p for p in doc['precincts'] if p['name'] == 'Harwich Republican Town Committee'), None)
    if unit is None or len(unit['seats']) != 35:
        raise ValueError('Harwich capacity no longer matches the state workbook')
    statuses = [s['status'] for s in unit['seats']]
    if statuses not in (['unknown'] * 35, ['filled'] * 4 + ['unknown'] * 31):
        raise ValueError('Existing Harwich status requires manual reconciliation')
    for i, seat in enumerate(unit['seats']):
        seat['status'] = 'filled' if i < 4 else 'unknown'
    doc['checked_at'] = CHECKED
    doc['as_of'] = CHECKED
    doc['totals']['filled'] = 4
    doc['totals']['unknown'] = doc['totals']['seats'] - 4
    doc['sources'] = [s for s in doc['sources'] if s['url'] not in (ROSTER_URL, RESULTS_URL)] + [
        {'url': ROSTER_URL, 'title': 'Harwich Republican Town Committee current officers, checked November 28, 2026',
         'type': 'roster', 'as_of': CHECKED, 'sha256': ROSTER_SHA},
        {'url': RESULTS_URL, 'title': 'Harwich Town Clerk official March 5, 2024 Republican primary return, town committee write-ins',
         'type': 'results', 'as_of': '2024-03-05', 'sha256': RESULTS_SHA},
    ]
    doc['coverage_note'] = 'All 2024 election ward/town committee position capacities are listed. Four Harwich officers are confirmed on the current party page and in the official 2024 return; other current occupants are unverified.'
    addition = ('Harwich has 35 authorized seats. Four different current officers are named on its party page and each appears with at least five votes in the clerk-attested 2024 Republican town committee return. Only those four are marked filled at the November 28, 2026 page check; other 2024 write-ins and any later appointments remain unknown. Officer names are omitted from this file.')
    if addition not in doc['notes']:
        doc['notes'] += ' ' + addition
    return doc


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: import-harwich-ma-roster.py ABOUT.html RESULTS.pdf')
    updated = build(Path(sys.argv[1]), Path(sys.argv[2]))
    COUNTY.write_text(json.dumps(updated, indent=1) + '\n')
    print('Harwich MA: 4 current officers verified among 35 town committee positions')
