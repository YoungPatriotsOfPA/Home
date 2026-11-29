#!/usr/bin/env python3
"""Verify Erie County's June 2026 elected GOP committee roster against county data.

Save the county PDF, then run this script with its path. This verifies named
election winners only; blank roster cells do not establish current vacancies.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'committee/erie.json'
URL = 'https://www.eriecountycouncilpa.gov/uploads/modules/resources/618899_erie_republican_committee_members_2026_pri..pdf'
SHA = '64e6f3e286c1064fe155aff2caf2146c914514b08ea506b92056b735808c53d4'
NEW_WINNERS = {
    'GIRARD TWP DISTRICT 2': 'WALTER ADDIS',
    'MILLCREEK TWP DISTRICT 20': 'BARBARA J GUELCHER',
}


def main(pdf_path):
    raw = Path(pdf_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('Erie roster PDF changed; review the revised roster before importing')
    report = subprocess.run(['pdftotext', '-layout', str(pdf_path), '-'],
                            capture_output=True, text=True, check=True).stdout
    if 'Elected in the 2026 General Primary Election' not in report or 'Last updated 6/8/2026' not in report:
        raise ValueError('PDF does not identify the expected June 2026 elected-member roster')
    data = json.loads(TARGET.read_text())
    if not any(source['url'] == URL and source.get('sha256') == SHA for source in data['sources']):
        raise ValueError('County data does not cite this exact roster PDF')
    found = 0
    for precinct in data['precincts']:
        name = precinct['name']
        rows = [line for line in report.splitlines() if line == name or line.startswith(name + ' ')]
        if len(rows) != 1:
            raise ValueError(f'Expected exactly one roster row for {name}; found {len(rows)}')
        roster_names = rows[0][len(name):].strip()
        holders = [seat['holder'] for seat in precinct['seats'] if seat['status'] == 'filled']
        for holder in holders:
            if not re.search(r'(?<!\w)' + re.escape(holder) + r'(?!\w)', roster_names):
                raise ValueError(f'{name}: filled holder {holder!r} absent from roster')
        if roster_names:
            found += 1
        if name in NEW_WINNERS and NEW_WINNERS[name] not in holders:
            raise ValueError(f'{name}: elected write-in winner missing from county data')
    if found != 33:
        raise ValueError(f'Expected 33 named precinct rows; found {found}')
    if (data['totals']['seats'], data['totals']['filled'], data['totals']['unknown']) != (298, 49, 228):
        raise ValueError('Erie seat totals changed; review before accepting this roster audit')
    print('Erie roster verified: 33 named precinct rows, 49 filled seats, 228 unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: verify-erie-2026-roster.py <saved-county-roster.pdf>')
    main(sys.argv[1])
