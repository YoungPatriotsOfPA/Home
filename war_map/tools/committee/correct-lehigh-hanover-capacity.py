#!/usr/bin/env python3
"""Reconcile Lehigh Hanover committee capacity with the 2026 county PDF.

Run with the downloaded county 2026 Summary Results Report PDF. This fixes
capacity only; it makes no inference about write-in winners or current vacancy.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'committee/lehigh.json'
REPORT_URL = 'https://www.lehighcounty.org/Portals/0/PDF/Voter/Election%20Results/ResultsSummary060126a.pdf'
REPORT_SHA = '00886325e4492cd33fccd8d676074ce6fb21ade14735cc91b83ac5be9905dcf4'
PARTY_URL = 'https://lehighgop.com/become-a-committee-member/'
NOTE = ('The Hanover contest is Vote For 2 in the county 2026 precinct report; '
        'both positions are retained as unknown because write-in totals do not '
        'identify certified winners or current occupants.')


def main(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == REPORT_SHA, 'Official county PDF changed; inspect before updating'
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    matches = re.findall(r'REP Member of the County Committee Hanover\s+Vote For (\d+)', text)
    assert matches == ['2'], f'Unexpected Hanover contest allocation: {matches!r}'
    doc = json.loads(TARGET.read_text())
    assert any(source['url'] == REPORT_URL and source.get('sha256') == REPORT_SHA for source in doc['sources'])
    precincts = [p for p in doc['precincts'] if p['name'] == 'Hanover']
    assert len(precincts) == 1
    seats = precincts[0]['seats']
    assert len(seats) in (1, 2) and all(s == {'seat': 'Member', 'status': 'unknown'} for s in seats)
    if len(seats) == 1:
        seats.append({'seat': 'Member', 'status': 'unknown'})
    if not any(source['url'] == PARTY_URL for source in doc['sources']):
        doc['sources'].append({
            'url': PARTY_URL,
            'title': 'Lehigh County Republican Committee: two members elected per precinct in midterm primaries',
            'type': 'party_rules', 'as_of': '2026-11-28',
        })
    doc['checked_at'] = '2026-11-28'
    doc['totals']['seats'] = sum(len(p['seats']) for p in doc['precincts'])
    doc['totals']['unknown'] = sum(s['status'] == 'unknown' for p in doc['precincts'] for s in p['seats'])
    assert doc['totals']['seats'] == 316 and doc['totals']['unknown'] == 235
    doc['notes'] = doc['notes'].replace(
        "Each of 158 precincts has one 'REP Member of the County Committee' contest (157 vote for 2, 1 vote for 1); seats are labeled 'Member'.",
        "Each of 158 precincts has one 'REP Member of the County Committee' contest, vote for 2; seats are labeled 'Member'.",
    )
    if NOTE not in doc['notes']:
        doc['notes'] += ' ' + NOTE
    assert '157 vote for 2, 1 vote for 1' not in doc['notes']
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Lehigh Hanover: two unknown positions verified; county total 316')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: correct-lehigh-hanover-capacity.py <county-summary.pdf>'
    main(Path(sys.argv[1]))
