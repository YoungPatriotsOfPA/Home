#!/usr/bin/env python3
"""Build the partial Northwest Hills CT RTC inventory from Harwinton's clerk notice.

Usage: python3 -I war_map/tools/import-northwest-hills-ct-committee.py HARWINTON.pdf
"""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/ct/committee/northwest-hills-planning-region.json'
NOTICE_URL = 'https://www.harwinton.gov/DocumentCenter/View/828/LEGAL-NOTICE-endorsements-Republican'
NOTICE_SHA = 'e484be164963798622340290fef35360be0bc0592d6a99b4b698fa692147a8ce'
REGION_URL = 'https://portal.ct.gov/-/media/OPM/IGPP/Municipal-Directories/Municipalities-Planning-Region-COG.pdf'


def main(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != NOTICE_SHA:
        raise ValueError('Harwinton notice changed; inspect source before updating')
    text = ' '.join(subprocess.check_output(
        ['pdftotext', '-layout', str(path), '-'], text=True).split())
    for phrase in ('24 Republican party-endorsed candidates for the Town of Harwinton',
                   'Town Committee Members to be elected, under party rules, is 30.',
                   'Municipal Clerk of Harwinton'):
        if phrase not in text:
            raise ValueError(f'Expected clerk notice text missing: {phrase}')
    data = {
        'county': 'Northwest Hills Planning Region',
        'checked_at': '2026-11-28',
        'method': 'seat_allocation',
        'election': '2026 Republican town committee selection in Harwinton',
        'as_of': '2026-11-28',
        'seats_per_precinct': None,
        'sources': [
            {'url': NOTICE_URL,
             'title': 'Harwinton Town Clerk 2026 legal notice: 30 at-large Republican town committee positions, 24 endorsed candidates',
             'type': 'candidate_listing', 'as_of': '2026-11-28', 'sha256': NOTICE_SHA},
            {'url': REGION_URL,
             'title': 'Connecticut OPM municipality-to-planning-region directory: Harwinton in Northwest Hills',
             'type': 'directory', 'as_of': '2026-11-28'},
        ],
        'precincts': [{'name': 'Harwinton Republican Town Committee at-large',
                       'seats': [{'seat': f'Member {i}', 'status': 'unknown'}
                                 for i in range(1, 31)]}],
        'totals': {'precincts': 1, 'seats': 30, 'filled': 0,
                   'empty': 0, 'empty_no_filer': 0, 'unknown': 30},
        'coverage': 'partial',
        'coverage_note': 'Harwinton has 30 authorized Republican town committee positions. Other Northwest Hills towns are not inventoried. All occupants and vacancies remain unverified.',
        'notes': 'The Harwinton clerk notice lists 24 endorsed candidates and a conditional March 3, 2026 primary. It establishes capacity, not final election or current membership. Six positions without initial endorsements are not asserted vacant. Source checked November 28, 2026.',
    }
    if TARGET.exists() and json.loads(TARGET.read_text()) != data:
        raise ValueError('Existing Northwest Hills record differs; merge manually')
    TARGET.write_text(json.dumps(data, indent=2) + '\n')
    print('Northwest Hills CT: 30 Harwinton positions; occupancy unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: import-northwest-hills-ct-committee.py HARWINTON.pdf')
    main(Path(sys.argv[1]))
