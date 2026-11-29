#!/usr/bin/env python3
"""Audit official RI Republican district-committee filing ZIPs.

The Secretary of State archives mix scanned documents with generated notices
that no organization filing was received. This script inventories the two
classes; a scanned document still needs human review before it is used as a
roster. Neither class proves current occupancy or vacancy.

Usage: python3 -I war_map/tools/audit-ri-district-filings.py HOUSE.zip SENATE.zip
"""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path


ARCHIVES = {
    'house': {
        'sha256': 'd94639558ae77424ec553845ce4cc4f22280a42a8847e799c7fad3c8860bc582',
        'prefix': 'RepublicanRepresentativeD',
        'districts': 75,
    },
    'senate': {
        'sha256': '5f49156509838df0a8b8f3a4da5ef6dab8a38040cb2dd3fe5a39c45c18fa1b87',
        'prefix': 'RepublicanSenateD',
        'districts': 38,
    },
}


def audit(kind, path):
    spec = ARCHIVES[kind]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != spec['sha256']:
        raise ValueError(f'{kind} archive SHA-256 changed: {digest}; review this edition first')
    notices, scanned = [], []
    with zipfile.ZipFile(path) as archive:
        names = {n for n in archive.namelist()
                 if re.fullmatch(re.escape(spec['prefix']) + r'\d+\.pdf', n)}
        expected = {f"{spec['prefix']}{n}.pdf" for n in range(1, spec['districts'] + 1)}
        if names != expected:
            raise ValueError(f'{kind} district PDFs changed; missing={sorted(expected - names)}, extra={sorted(names - expected)}')
        for n in range(1, spec['districts'] + 1):
            name = f"{spec['prefix']}{n}.pdf"
            with tempfile.NamedTemporaryFile(suffix='.pdf') as temp:
                temp.write(archive.read(name))
                temp.flush()
                result = subprocess.run(['pdftotext', temp.name, '-'], capture_output=True, text=True, check=True)
            (notices if 'has not received a' in result.stdout else scanned).append(n)
    return {'archive_sha256': digest, 'no_filing_notice_districts': notices,
            'scanned_documents_needing_review': scanned}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('house', type=Path)
    parser.add_argument('senate', type=Path)
    args = parser.parse_args()
    print(json.dumps({kind: audit(kind, getattr(args, kind)) for kind in ARCHIVES}, indent=2))


if __name__ == '__main__':
    main()
