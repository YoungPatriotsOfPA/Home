#!/usr/bin/env python3
"""Reconcile Barnstable's 2024 Republican town committee election result.

Download the Town Clerk's official presidential-primary PDF at URL below and
pass its local path. The script checks all 35 winners and the 36th candidate
before updating the election-date seats. It does not verify current membership.
"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ma/committee/barnstable-county.json'
URL = ('https://barnstable.gov/Departments/TownClerk/Results/'
       'Town%20of%20Barnstable%20OFFICIAL%20Presidential%20Primary%2003-05-2024.pdf')
# Clerk return pages 4–5. Sorted by townwide votes, not by ballot order.
WINNERS = [
    ('STEVEN G. XIARHOS', 3990),
    ('WILLIAM L. CROCKER, JR.', 3042),
    ('JUDITH ANESSA CROCKER', 2788),
    ('CHRISTOPHER ROBERT LAUZON', 2500),
    ('CHRISTINA NICOLE LAUZON', 2299),
    ('HENRY C. FARNHAM', 2178),
    ('MICHAEL EDWARD DUMAS', 2163),
    ('KIMBERLY A. FARNHAM', 2110),
    ('TARA A. BROADHURST', 2052),
    ('ERIC REINHOLD STEINHILBER', 2023),
    ('FLOYD J. SILVIA', 1986),
    ('PAUL R. GAGE', 1979),
    ('MARISSA AUBRIE NOBLE', 1961),
    ('MAXWELL A. MITROKOSTAS', 1940),
    ('MICHAEL R. CURTIS', 1890),
    ('JOHN D. ALDEN', 1887),
    ('RICHARD FRANCIS SCHIFFMANN', 1878),
    ('ROBERT F. DWYER', 1868),
    ('MARY BYRNE', 1857),
    ('JOSEPH VINCENT DELLA MORTE', 1846),
    ('ABBOTT ROSS DAVIDSON', 1844),
    ('WOLFGANG FATTLER', 1838),
    ('JOSEPH B. GILL', 1838),
    ('MARK JAMES DESPOTOPULOS', 1837),
    ('KATHLEEN MARY SHEERIN', 1836),
    ('MARLEECE E. LYON', 1822),
    ('KIMBERLY MARIE BYRNE', 1818),
    ('DONALD C. LYNDE', 1812),
    ('MARK STEPHEN BYRNE', 1811),
    ('ANTHONY ALVA', 1807),
    ('ALAN HORVITZ', 1805),
    ('DARALYN ANDREA HEYWOOD', 1769),
    ('DANIELLE MARIE BLAUNER', 1765),
    ('MICHAEL JOSEPH DOUD', 1758),
    ('DANIEL LUCZKOW', 1740),
]
NEXT_CANDIDATE = ('KINNET A. EHRING', 1720)


def verify_pdf(path):
    content = subprocess.run(['pdftotext', '-raw', str(path), '-'],
                             check=True, text=True, capture_output=True).stdout
    if 'TOWN COMMITTEE (REP)' not in content:
        raise ValueError('Republican town committee result table not found')
    block = content.split('TOWN COMMITTEE (REP)', 1)[1].split(
        'PRESIDENTIAL PREFERENCE (LIB)', 1)[0]
    for name, votes in WINNERS + [NEXT_CANDIDATE]:
        # Allow the 13 precinct columns to wrap, but require the reported total.
        pattern = re.escape(name) + r'\s+(?:\d+\s+){13}' + str(votes) + r'\b'
        if not re.search(pattern, block):
            raise ValueError(f'Barnstable result changed: {name} ({votes})')
    if len(WINNERS) != 35 or WINNERS[-1][1] <= NEXT_CANDIDATE[1]:
        raise ValueError('The 35-seat vote cutoff changed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.pdf)
    county = json.loads(COUNTY.read_text())
    unit = next(p for p in county['precincts']
                if p['name'] == 'Barnstable Republican Town Committee')
    if len(unit['seats']) != 35:
        raise ValueError('Expected 35 Barnstable positions')
    checked_at = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    for i, (name, _) in enumerate(WINNERS):
        seat = unit['seats'][i]
        if seat['status'] != 'unknown' and not (
            seat.get('holder') == name and seat.get('source_url') == URL
        ):
            raise ValueError(f'Later evidence occupies {seat["seat"]}; reconcile manually')
        seat.update(status='filled', holder=name, source_url=URL,
                    source_checked_at=checked_at)
    county['sources'] = [s for s in county['sources'] if s['url'] != URL]
    county['sources'].append({
        'url': URL,
        'title': 'Town of Barnstable official March 5, 2024 Republican presidential-primary return, town committee, pages 4–5: 35 highest vote totals',
        'type': 'results', 'as_of': '2024-03-05',
    })
    county['checked_at'] = checked_at
    county['totals']['filled'] = sum(s['status'] == 'filled' for p in county['precincts'] for s in p['seats'])
    county['totals']['unknown'] = sum(s['status'] == 'unknown' for p in county['precincts'] for s in p['seats'])
    marker = ' Barnstable official result check: '
    county['notes'] = county['notes'].split(marker)[0] + marker + (
        'The town clerk published 53 named Republican town-committee candidates '
        'for 35 positions in the March 5, 2024 primary. The 35th candidate '
        'received 1,740 votes and the 36th received 1,720. The 35 highest '
        'named candidates are recorded as elected at that primary; their '
        'current membership and any later changes remain unverified.')
    print(json.dumps({'barnstable_2024_winners': 35,
                      'county_filled': county['totals']['filled'],
                      'county_unknown': county['totals']['unknown']}))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
