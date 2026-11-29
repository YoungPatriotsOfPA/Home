#!/usr/bin/env python3
"""Create Bristol County, RI's cautious committee source-directory record.

Download https://bristolri.gov/385/Elections---Board-of-Canvassers as HTML and
pass the snapshot as the sole argument. A primary date is not a member roster.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/ri/committee/bristol-county.json'
BOE_URL = 'https://bristolri.gov/385/Elections---Board-of-Canvassers'
BOE_SHA = '30f843ae71be0190f3d292666f6ca3759add73f5249562eb58bda62954a8798b'
LAW_URL = 'https://webserver.rilegislature.gov/Statutes/TITLE17/17-12/17-12-6.htm'


def main(path):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BOE_SHA, 'Town election page changed; review it first'
    text = raw.decode('utf-8', errors='replace')
    assert 'Bristol has two elections in 2026' in text
    assert 'September 9' in text and 'November 3' in text
    doc = {
        'county': 'Bristol County',
        'checked_at': '2026-11-28',
        'method': 'none_found',
        'election': 'September 9, 2026 Primary',
        'as_of': '2026-11-28',
        'sources': [
            {'url': LAW_URL, 'title': 'Rhode Island law § 17-12-6: party town committees elected in even-year primaries', 'type': 'rules', 'as_of': '2026-11-28'},
            {'url': BOE_URL, 'title': 'Bristol Board of Canvassers 2026 election directory; no committee seat roster supplied', 'type': 'directory', 'as_of': '2026-11-28', 'sha256': BOE_SHA},
        ],
        'precincts': [],
        'totals': {'precincts': 0, 'seats': 0, 'filled': 0, 'empty': 0, 'empty_no_filer': 0, 'unknown': 0},
        'coverage': 'partial',
        'coverage_note': 'Bristol, Barrington, and Warren Republican town committee allocations and current member rosters are unverified. Zero listed seats is not a vacancy count.',
        'notes': 'The Bristol town election page documents the 2026 primary but does not identify committee candidates, certified winners, authorized positions, or subsequent appointments. A dated official committee filing or county canvass is needed before publishing a seat count.',
    }
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Bristol County: source directory only; committee inventory remains unknown')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: import-bristol-ri-directory.py <town-election-page.html>'
    main(sys.argv[1])
