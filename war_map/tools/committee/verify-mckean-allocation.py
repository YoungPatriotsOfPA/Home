#!/usr/bin/env python3
"""Check McKean GOP's 2026 two-seat precinct allocation; not occupancy.

Download the PA Department of State 2026 primary supplemental report and
McKean's postprimary statistical sample, then pass their PDF paths. The county
election notice cited in committee/mckean.json says one male and one female
Republican committee member per precinct; the state sources cross-check the
2026 precinct count and the ballot's two distinct committee-member slots.

State report: https://www.pa.gov/content/dam/copapwp-pagov/en/vote/elections/pados_enrsupplementalboard_2026primary.pdf
State sample: https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/reports/2026-postprimary-election-reports/mckean-2-percent-statistical-sample.pdf
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/mckean.json'
REPORT_SHA256 = '39eedcb8253edea3639b07cc13d43639ce4339407c7847d39cd0a189f7bd01dc'
SAMPLE_SHA256 = '95a677808dff496176a25286271d7a36df55551e04414b59f85d53913367627a'


def extract(path, expected_hash):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected_hash:
        raise ValueError(f'{path} changed: SHA256 {actual}')
    return subprocess.run(['pdftotext', '-layout', str(path), '-'],
                          capture_output=True, text=True, check=True).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state_precinct_report_pdf', type=Path)
    parser.add_argument('statistical_sample_pdf', type=Path)
    args = parser.parse_args()
    report = extract(args.state_precinct_report_pdf, REPORT_SHA256)
    sample = extract(args.statistical_sample_pdf, SAMPLE_SHA256)
    if not re.search(r'McKEAN\s+42\s+42\s+100\.00%', report):
        raise ValueError('State 2026 primary report does not show 42 McKean precincts')
    if len(re.findall(r'McKean County Republican Committee Member\s+Bradford Twp\. 3rd District\s+Republican \((?:female|male)', sample)) < 2:
        raise ValueError('State sample does not show separate male and female GOP committee slots')

    county = json.loads(COUNTY.read_text())
    if county['method'] != 'seat_allocation' or county['seats_per_precinct'] != 2:
        raise ValueError('McKean allocation metadata differs from source evidence')
    if county['totals'] != {'precincts': 42, 'seats': 84, 'filled': 0,
                            'empty': 0, 'empty_no_filer': 0, 'unknown': 84}:
        raise ValueError('McKean totals differ from source evidence')
    if len(county['precincts']) != 42:
        raise ValueError('McKean inventory does not have 42 precincts')
    for row in county['precincts']:
        seats = row['seats']
        if [(s['seat'], s['status']) for s in seats] != [
            ('Male member', 'unknown'), ('Female member', 'unknown')
        ]:
            raise ValueError(f"Unverified occupancy or capacity: {row['name']}")
    print('McKean verified: 42 precincts, 84 allocated seats; occupancy unknown')


if __name__ == '__main__':
    main()
