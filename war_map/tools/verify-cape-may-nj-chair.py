#!/usr/bin/env python3
"""Verify Cape May's county GOP chair without adding another district seat.

Usage: python3 -I war_map/tools/verify-cape-may-nj-chair.py NJGOP.html [--write]
Save the NJ Republican Party county leadership page linked below as NJGOP.html.
"""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/nj/committee/cape-may-county.json'
URL = 'https://www.njgop.org/leadership/counties/'
SHA256 = 'd38782af6a28253128e3324c73401b7c07f8423756170e7f0c0ea311374deb4d'
CHECKED = '2026-11-28'


def refresh(page):
    if hashlib.sha256(page.read_bytes()).hexdigest() != SHA256:
        raise ValueError('NJ GOP leadership page changed; review before import')
    html = page.read_text()
    section = html.split('Cape May', 1)[1].split('Cumberland', 1)[0]
    if section.count('Michael Donohue') != 1 or 'Chairman' not in section:
        raise ValueError('Cape May chair listing does not match reviewed page')
    doc = json.loads(COUNTY.read_text())
    if doc['county'] != 'Cape May County' or doc['coverage'] != 'full':
        raise ValueError('Cape May inventory changed')
    source = {'url': URL,
              'title': 'New Jersey Republican Party county leadership directory: Cape May chair Michael Donohue',
              'type': 'roster', 'as_of': CHECKED, 'sha256': SHA256}
    if URL not in {item['url'] for item in doc['sources']}:
        doc['sources'].append(source)
    elif next(item for item in doc['sources'] if item['url'] == URL) != source:
        raise ValueError('NJ GOP source entry changed')
    leader = {'role': 'Cape May County GOP Chair', 'name': 'Michael Donohue',
              'source_url': URL, 'checked_at': CHECKED}
    current = [item for item in doc.get('verified_leadership', []) if item['role'] != leader['role']]
    doc['verified_leadership'] = current + [leader]
    doc['checked_at'] = CHECKED
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc = refresh(args.page)
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Cape May NJ: county chair verified separately from 254 term seats')


if __name__ == '__main__':
    main()
