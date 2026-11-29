#!/usr/bin/env python3
"""Compare Cape May's 2024 committee districts with the official 2026 polling notice.

Download the county Board of Elections notice linked below, then run:

  python3 -I war_map/tools/verify-cape-may-nj-districts.py NOTICE.pdf

This checks the documented Lower Township polling change. The 2024–2028
committee term still uses 2024 election units in the June 2026 board roster.
Review a new party allocation before carrying these labels into the next term.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/nj/committee/cape-may-county.json'
NOTICE_URL = 'https://capemaycountynj.gov/DocumentCenter/View/13386/2026-PRIMARY-ELECTION-JUNE-2-CAPE-MAY-COUNTY-5-PAGES'
NOTICE_SHA256 = '409e15e36d8b4c7682c4296e353937f9cdb95da8cb1ed1bfae1b52d199e04ee1'


def current_lower_districts(pdf):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != NOTICE_SHA256:
        raise ValueError(f'Unexpected official notice SHA-256: {digest}')
    text = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], check=True,
                          capture_output=True, text=True).stdout
    if 'CAPE MAY COUNT Y POLLING PLACES 2026' not in text:
        raise ValueError('2026 polling notice marker missing')
    section = text.split('CAPE MAY COUNT Y POLLING PLACES 2026', 1)[1]
    section = section.split('LOWER TOWNSHIP', 1)[1].split('MIDDLE TOWNSHIP', 1)[0]
    ward = None
    districts = set()
    for line in section.splitlines():
        left = line[:70].strip()  # The notice prints two municipality columns.
        heading = re.fullmatch(r'([123])(?:st|nd|rd) Ward', left)
        if heading:
            ward = int(heading.group(1))
            continue
        match = re.match(r'Districts?\s+((?:\d+\s*,\s*)*\d+)\b', left)
        if match and ward:
            for number in re.findall(r'\d+', match.group(1)):
                label = f'W{ward}-D{int(number)}'
                if label in districts:
                    raise ValueError(f'Duplicate 2026 district: {label}')
                districts.add(label)
    if len(districts) != 28:
        raise ValueError(f'Expected 28 Lower Township districts, found {len(districts)}')
    return districts


def committee_lower_districts():
    county = json.loads(COUNTY.read_text())
    if county['coverage'] != 'full' or county['as_of'] != '2026-06-26':
        raise ValueError('Cape May term inventory was changed; review allocation evidence')
    if county['totals'] != {'precincts': 127, 'seats': 254, 'filled': 216,
                            'empty': 0, 'empty_no_filer': 0, 'unknown': 38}:
        raise ValueError('Cape May historical seat totals changed; review source evidence')
    if len({p['name'] for p in county['precincts']}) != 127:
        raise ValueError('Expected 127 distinct historical committee districts')
    if any(len(p['seats']) != 2 for p in county['precincts']):
        raise ValueError('Historical committee districts must have two seats each')
    names = [p['name'] for p in county['precincts'] if p['name'].startswith('Township of Lower')]
    districts = set()
    for name in names:
        match = re.search(r'W[123]-D\d+$', name)
        if not match:
            raise ValueError(f'Unexpected 2024 committee district label: {name}')
        districts.add(match.group())
    if len(names) != 28 or len(districts) != 28:
        raise ValueError('Expected 28 distinct 2024 Lower Township committee districts')
    return districts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('notice_pdf', type=Path)
    args = parser.parse_args()
    current = current_lower_districts(args.notice_pdf)
    prior = committee_lower_districts()
    added = sorted(current - prior)
    removed = sorted(prior - current)
    if (added, removed) != (['W1-D9'], ['W2-D11']):
        raise ValueError(f'Unexpected 2024-to-2026 district change: +{added}, -{removed}')
    print(json.dumps({'notice': NOTICE_URL, '2024_committee_units': len(prior),
                      '2026_polling_districts': len(current), 'added': added,
                      'removed': removed, 'next_term_allocation_verified': False}))


if __name__ == '__main__':
    main()
