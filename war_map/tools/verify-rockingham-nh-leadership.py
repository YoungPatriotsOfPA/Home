#!/usr/bin/env python3
"""Check Rockingham GOP's 2025-2026 board without assigning apportioned seats.

Save https://rockinghamcountygop.com/about/ as HTML, then run this script
with its path. Add --write after review. The county chair has conflicting
names on the county and state party pages, so this script leaves that role out.
"""
import argparse
import hashlib
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/nh/committee/rockingham-county.json'
URL = 'https://rockinghamcountygop.com/about/'
SHA256 = '41fee280b5cd55737f2da492a72846cc52054bee1d5a31b9477370dafb50d3ea'
CHECKED = '2026-11-28'
EXPECTED = [
    ('Srinivasan “Ravi” Ravikumar', 'Chairman'),
    ('Peter Torosian', 'Vice Chair'),
    ('Bill Smith', 'Treasurer'),
    ('Cynthia Finn', 'Secretary'),
    ('Pam Skinner', 'Assistant Secretary'),
    ('Jim Scamman', 'Interim Area 1 Chair'),
    ('Mary Bartel', 'Area 2 Chair'),
    ('Jim Michaud', 'Area 3 Chair'),
]


def board(raw):
    page = raw.decode('utf-8')
    part = page.split('2025-2026 Executive Board', 1)[1].split('Sign up for updates', 1)[0]
    pieces = re.findall(r'<p class="gb-headline [^"]+ gb-headline-text">(.*?)</p>', part, re.S)
    clean = lambda s: html.unescape(re.sub('<[^>]+>', '', s)).strip()
    return list(zip((clean(s) for s in pieces[::2]), (clean(s) for s in pieces[1::2])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    raw = args.page.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256 or board(raw) != EXPECTED:
        raise ValueError('Rockingham board page changed; review before updating')
    doc = json.loads(COUNTY.read_text())
    if doc['county'] != 'Rockingham County' or doc['totals']['unknown'] != 99:
        raise ValueError('Rockingham apportioned seat inventory needs reconciliation')
    leadership = [item for item in doc.get('verified_leadership', [])
                  if not item['role'].startswith('Rockingham County ')]
    leadership += [
        {'role': 'Rockingham County ' + role, 'name': name,
         'source_url': URL, 'checked_at': CHECKED}
        for name, role in EXPECTED[1:]
    ]
    if args.write:
        doc['verified_leadership'] = leadership
        COUNTY.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n')
    elif doc.get('verified_leadership') != leadership:
        raise ValueError('Stored Rockingham leadership differs from source')
    print('Rockingham: seven county board leaders verified separately; 99 apportioned seats remain unknown')


if __name__ == '__main__':
    main()
