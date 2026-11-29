#!/usr/bin/env python3
"""Verify Union PA's 2026 two-seat Republican county committee capacity.

Pass saved PDFs from the county's 2022 primary notice, the PA Department of
State's 2026 primary statistical sample, and its 2026 primary precinct report.
The sample confirms a current two-slot contest, not certified winners.

County notice: https://unioncountypa.org/wp-content/uploads/2022/04/UMOVA-combined-NOTICE-Primary-Election-2022-Primary-Copy-2-Copy.pdf
State sample: https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/reports/2026-postprimary-election-reports/union---2-percent-statistical-sample-reporting-gp26.pdf
State report: https://www.pa.gov/content/dam/copapwp-pagov/en/vote/elections/pados_enrsupplementalboard_2026primary.pdf
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/union.json'
HASHES = (
    '1f99087188c9b3ee09aeb3abe9dbda0e60cdf91466514d4640872fb6b74cc73b',
    '35667061290b623425d8cd291029ae5ced0effaade145e97160e2c2c1f26c51e',
    '39eedcb8253edea3639b07cc13d43639ce4339407c7847d39cd0a189f7bd01dc',
)


def extract(path, expected):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f'{path} changed: SHA256 {actual}')
    return subprocess.run(['pdftotext', '-layout', str(path), '-'],
                          capture_output=True, text=True, check=True).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('county_2022_notice_pdf', type=Path)
    parser.add_argument('state_2026_sample_pdf', type=Path)
    parser.add_argument('state_2026_precinct_report_pdf', type=Path)
    args = parser.parse_args()
    notice, sample, report = [extract(path, digest) for path, digest in zip(
        (args.county_2022_notice_pdf, args.state_2026_sample_pdf,
         args.state_2026_precinct_report_pdf), HASHES)]
    if not re.search(r'MEMBER OF REPUBLICAN COUNTY COMMITTEE\s+[–-]\s+Vote for not more than TWO in the precinct where you are\s+registered to vote', notice):
        raise ValueError('County notice does not establish two seats in each precinct')
    if 'White Deer 3/Election Day' not in sample:
        raise ValueError('State sample does not identify the sampled precinct')
    if len(re.findall(r'Member of Republican County Committee\s+Precinct\s+Republican\s+(?:THOMPSON, JEFF|NO CANDIDATE)', sample)) < 2:
        raise ValueError('State sample does not show two Republican committee ballot slots')
    if not re.search(r'UNION\s+26\s+26\s+100\.00%', report):
        raise ValueError('State 2026 primary report does not show 26 Union precincts')

    county = json.loads(COUNTY.read_text())
    if county['method'] != 'seat_allocation' or county['seats_per_precinct'] != 2:
        raise ValueError('Union allocation metadata differs from source evidence')
    if county['totals'] != {'precincts': 26, 'seats': 52, 'filled': 0,
                            'empty': 0, 'empty_no_filer': 0, 'unknown': 52}:
        raise ValueError('Union totals differ from source evidence')
    if len(county['precincts']) != 26:
        raise ValueError('Union inventory does not have 26 precincts')
    for row in county['precincts']:
        if [(s['seat'], s['status']) for s in row['seats']] != [
            ('Member 1', 'unknown'), ('Member 2', 'unknown')
        ]:
            raise ValueError(f"Unverified occupancy or capacity: {row['name']}")
    print('Union verified: 26 election districts, 52 allocated seats; occupancy unknown')


if __name__ == '__main__':
    main()
