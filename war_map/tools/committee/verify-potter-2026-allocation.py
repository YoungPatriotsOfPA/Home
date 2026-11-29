#!/usr/bin/env python3
"""Check Potter's 2026 GOP committee contests and conservative occupancy reset.

Download the PA Department of State Potter 2026 postprimary statistical sample:
https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/reports/2026-postprimary-election-reports/potter-2-percent-statistical-sample.pdf
The county's full official 2026 summary is cited in committee/potter.json but
currently blocks direct download. A statistical sample cannot name all winners.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/potter.json'
SAMPLE_SHA256 = 'f6d55ebb4fc5c19c5ff7422d74a7dfb90589d5cf494f5ca7fe8176dc5cbccd16'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state_sample_pdf', type=Path)
    args = parser.parse_args()
    actual = hashlib.sha256(args.state_sample_pdf.read_bytes()).hexdigest()
    if actual != SAMPLE_SHA256:
        raise ValueError(f'State sample changed: SHA256 {actual}')
    sample = subprocess.run(['pdftotext', '-layout', str(args.state_sample_pdf), '-'],
                            capture_output=True, text=True, check=True).stdout
    for office in ('Committeeman', 'Committeewoman'):
        if not re.search(rf'^{office}\s+Municipality\s+Republican', sample, re.M):
            raise ValueError(f'2026 state sample lacks Republican {office} ballot row')

    county = json.loads(COUNTY.read_text())
    if county['method'] != 'seat_allocation' or county['seats_per_precinct'] != 2:
        raise ValueError('Potter allocation metadata differs from ballot evidence')
    if county['totals'] != {'precincts': 32, 'seats': 64, 'filled': 0,
                            'empty': 0, 'empty_no_filer': 0, 'unknown': 64}:
        raise ValueError('Potter totals retain stale 2024 occupancy')
    if len(county['precincts']) != 32:
        raise ValueError('Potter inventory does not contain 32 precincts')
    for precinct in county['precincts']:
        if [(s['seat'], s['status']) for s in precinct['seats']] != [
            ('Committeeman', 'unknown'), ('Committeewoman', 'unknown')
        ]:
            raise ValueError(f"Stale occupancy or wrong capacity: {precinct['name']}")
    print('Potter verified: 2026 GOP committee ballot roles, 64 allocated seats; occupancy unknown')


if __name__ == '__main__':
    main()
