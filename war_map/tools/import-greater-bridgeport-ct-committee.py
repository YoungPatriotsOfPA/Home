#!/usr/bin/env python3
"""Build the partial Greater Bridgeport CT committee record from Easton RTC.

Usage: python3 -I war_map/tools/import-greater-bridgeport-ct-committee.py EASTON.html
Save https://www.eastonrtc.org/about as the local snapshot first.
"""

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/ct/committee/greater-bridgeport-planning-region.json'
SOURCE_URL = 'https://www.eastonrtc.org/about'
SOURCE_SHA = '80796e8e779218623496718d0ffc3c4a96d7977324550db4bde8c781fec1a251'
REGION_URL = 'https://portal.ct.gov/-/media/OPM/IGPP/Municipal-Directories/Municipalities-Planning-Region-COG.pdf'


def main(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Easton party page changed; inspect source before refreshing')
    text = raw.decode('utf-8')
    if ('made up of 30 members' not in text or 'Easton Republican Town Committee Members' not in text):
        raise ValueError('Easton 30-member committee statement missing')
    doc = {
        'county': 'Greater Bridgeport Planning Region',
        'checked_at': '2026-11-28',
        'method': 'seat_allocation',
        'election': 'Easton Republican Town Committee biennial term; current membership unverified',
        'as_of': '2026-11-28',
        'seats_per_precinct': None,
        'sources': [
            {'url': SOURCE_URL, 'title': 'Easton RTC leaders page: 30 elected full committee members, up to 10 separate associates; page date not stated',
             'type': 'party_rules', 'as_of': '2026-11-28', 'sha256': SOURCE_SHA},
            {'url': REGION_URL, 'title': 'Connecticut OPM municipality-to-planning-region directory: Easton in Greater Bridgeport',
             'type': 'directory', 'as_of': '2026-11-28'},
        ],
        'precincts': [{'name': 'Easton Republican Town Committee full members',
                       'seats': [{'seat': f'Member {i}', 'status': 'unknown'} for i in range(1, 31)]}],
        'totals': {'precincts': 1, 'seats': 30, 'filled': 0, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': 30},
        'coverage': 'partial',
        'coverage_note': 'The Easton party describes 30 elected full committee positions. Associates and emeritus roles are separate; other Greater Bridgeport towns are not inventoried. Current full members and vacancies are unverified.',
        'notes': 'The undated Easton party page lists four executive board officers but does not explicitly establish which of the 30 elected full-member positions they occupy. Officers are not added as separate seats or assumed to fill numbered positions. All 30 positions retain unknown occupancy. Source checked November 28, 2026.',
    }
    if TARGET.exists() and json.loads(TARGET.read_text()) != doc:
        raise ValueError('Existing Greater Bridgeport record differs; merge manually')
    TARGET.write_text(json.dumps(doc, indent=2) + '\n')
    print('Greater Bridgeport CT: 30 Easton positions; occupancy unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: import-greater-bridgeport-ct-committee.py EASTON.html')
    main(Path(sys.argv[1]))
