#!/usr/bin/env python3
"""Verify Sherborn's named 2024 Republican town-committee winners.

Download the Town of Sherborn's official March 5, 2024 presidential-primary
results PDF, then run this script with its path. Add --write after reviewing
the six-winner reconciliation. The PDF documents election outcomes, not current
membership or vacancies in the 2024–2028 term.
"""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ma/committee/middlesex-county.json'
URL = 'https://sherbornma.org/DocumentCenter/View/2205/Official-Results-March-7-2024?bidId='
SHA256 = '60dd7c4db606ee9aaecff00367e4259fe0a2d5a604c4b2df0ad2cc098dc4e27d'
WINNERS = {
    'David Leonard Dye': 217,
    'Kathleen A. Horigan': 241,
    'Brian Robert Blue': 240,
    'Kristina M. Johnson-Spilman': 237,
    'Matthew Aaron Tufts': 256,
    'Robert Joseph Botelho': 236,
}


def official_winners(pdf):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != SHA256:
        raise ValueError(f'Unexpected Sherborn PDF SHA-256: {digest}')
    text = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], check=True,
                          text=True, capture_output=True).stdout
    if 'PRESIDENTIAL PRIMARY MARCH 5, 2024' not in text or \
            'REPUBLICAN OFFICIAL RESULTS' not in text or \
            'TOWN COMMITTEE NAME' not in text:
        raise ValueError('Sherborn official result headings changed')
    block = text.split('REPUBLICAN OFFICIAL RESULTS\nTOWN COMMITTEE NAME', 1)
    if len(block) != 2:
        raise ValueError('Sherborn town-committee result table not found')
    rows = block[1].split('Write-Ins', 1)[0]
    for name, votes in WINNERS.items():
        if not re.search(r'\b' + re.escape(name) + r'\s+' + str(votes) + r'\b', rows):
            raise ValueError(f'Sherborn candidate result changed: {name}')
    if not re.search(r'Write-Ins\s+5\b', block[1]):
        raise ValueError('Sherborn write-in total changed')
    # Every named candidate has >200 votes while all write-ins combined have
    # five; each named candidate therefore necessarily ranks within 35 seats.
    return len(WINNERS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    winners = official_winners(args.pdf)
    county = json.loads(COUNTY.read_text())
    units = [unit for unit in county['precincts'] if unit['name'] == 'Sherborn Republican Town Committee']
    if len(units) != 1 or len(units[0]['seats']) != 35:
        raise ValueError('Expected one Sherborn unit with 35 election positions')
    unit = units[0]
    if any(seat['status'] not in ('filled', 'unknown') for seat in unit['seats']):
        raise ValueError('Unexpected existing Sherborn seat status')
    for index, seat in enumerate(unit['seats']):
        seat['status'] = 'filled' if index < winners else 'unknown'
        seat.pop('holder', None)
    county['sources'] = [source for source in county['sources'] if source['url'] != URL]
    county['sources'].append({
        'url': URL,
        'title': 'Town of Sherborn official March 5, 2024 Republican presidential-primary results: six named town-committee candidates each exceed all five write-in votes for 35 positions',
        'type': 'results', 'as_of': '2024-03-05', 'sha256': SHA256,
    })
    county['checked_at'] = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    county['totals']['filled'] = sum(
        seat['status'] == 'filled' for row in county['precincts'] for seat in row['seats'])
    county['totals']['unknown'] = county['totals']['seats'] - county['totals']['filled']
    marker = ' Sherborn result check: '
    county['notes'] = county['notes'].split(marker)[0] + marker + (
        'Official March 5, 2024 results show six named Republican town-committee '
        'candidates with 217–256 votes each for 35 positions; only five write-in '
        'votes were cast in total, so the six named candidates necessarily won. '
        'Their present membership is unverified; the other 29 positions remain '
        'unknown rather than vacant.')
    print(json.dumps({'sherborn_seats': 35, 'filled_at_2024_election': winners,
                      'unknown': 35 - winners, 'county_filled': county['totals']['filled']}))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=1) + '\n')


if __name__ == '__main__':
    main()
