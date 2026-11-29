#!/usr/bin/env python3
"""Verify Centre's two-per-precinct GOP committee capacity from public sources.

Download the party bylaws HTML and county May 2026 official election summary PDF,
then pass both paths. This verifies capacity only; appointments are not published.

Bylaws: https://centre.gop/the-bylaws-of-the-ccrc/
Summary: https://centrecountypa.gov/DocumentCenter/View/43878/Election-Summary
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/centre.json'
BYLAWS_SHA256 = '318d9ef26e151bf2fe34b36bd71dee9e55edb3844e12f73ed69293584bab7e29'
SUMMARY_SHA256 = 'ae328604786637ab2e2e7ef6aae36931557d3abbb61e30e509861eee8882ae43'


def require_sha(path, expected):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f'{path} changed: SHA256 {actual}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bylaws_html', type=Path)
    parser.add_argument('official_summary_pdf', type=Path)
    args = parser.parse_args()
    require_sha(args.bylaws_html, BYLAWS_SHA256)
    require_sha(args.official_summary_pdf, SUMMARY_SHA256)

    bylaws = args.bylaws_html.read_text().lower()
    if 'the membership of the ccrc shall consist of two registered republicans from each precinct or voting district' not in bylaws:
        raise ValueError('Article III two-member capacity is absent from party bylaws')
    if 'appointed by the chairman' not in bylaws:
        raise ValueError('Article III appointment authority is absent from party bylaws')

    summary = subprocess.run(['pdftotext', '-layout', str(args.official_summary_pdf), '-'],
                             capture_output=True, text=True, check=True).stdout
    if not re.search(r'Election Day Precincts Reporting\s+87 of 87\b', summary):
        raise ValueError('Official 2026 primary summary does not show 87 precincts')

    county = json.loads(COUNTY.read_text())
    if county['method'] != 'seat_allocation' or len(county['precincts']) != 87:
        raise ValueError('Centre inventory method or precinct count differs from sources')
    if county['seats_per_precinct'] != 2 or county['totals'] != {
        'precincts': 87, 'seats': 174, 'filled': 0, 'empty': 0,
        'empty_no_filer': 0, 'unknown': 174,
    }:
        raise ValueError('Centre county totals differ from verified capacity')
    for precinct in county['precincts']:
        if len(precinct['seats']) != 2 or any(s['status'] != 'unknown' for s in precinct['seats']):
            raise ValueError(f"Unverified occupancy or wrong capacity: {precinct['name']}")
    print('Centre verified: 87 precincts, 174 authorized seats; occupancy unknown')


if __name__ == '__main__':
    main()
