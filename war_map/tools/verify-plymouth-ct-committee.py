#!/usr/bin/env python3
"""Check Plymouth's 2026 RTC allocation against the Town Clerk notice.

Download the official PDF from SOURCE_URL, then run:
  python3 -I war_map/tools/verify-plymouth-ct-committee.py notice.pdf

This checks authorized seats and endorsements, not elected members or vacancies.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


SOURCE_URL = ('https://www.plymouthct.gov/media/Town%20Clerk/'
              '2026%20LN%20Rep%20Twn%20Comm%20Endorsements.pdf')
SOURCE_SHA256 = '865ad27142b4f84aa0f7e9b0d023ff8d8ac49c1f3c246b1fd19d16123bc2d6cd'
COUNTY = (Path(__file__).resolve().parents[1] / 'states/ct/committee/'
          'naugatuck-valley-planning-region.json')
TOWN_NAME = 'Plymouth Republican Town Committee at-large'


def normalize(text):
    return re.sub(r'\s+', ' ', text).lower()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('notice_pdf', type=Path)
    args = parser.parse_args()
    if not args.notice_pdf.is_file():
        parser.error('notice PDF does not exist')
    digest = hashlib.sha256(args.notice_pdf.read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f'Unexpected official notice SHA-256: {digest}')
    text = subprocess.run(['pdftotext', '-layout', str(args.notice_pdf), '-'],
                          check=True, capture_output=True, text=True).stdout
    notice = normalize(text)
    required = [
        r'40 republican party-endorsed candidates for the town of plymouth',
        r'the number of town committee members to be elected, under party rules, is 45',
        r'dated this 20th day of january 2026',
    ]
    for phrase in required:
        if phrase not in notice:
            raise ValueError(f'Official notice phrase missing: {phrase}')
    data = json.loads(COUNTY.read_text())
    sources = [s for s in data['sources'] if s['url'] == SOURCE_URL]
    if (len(sources) != 1 or sources[0]['as_of'] != '2026-01-20'
            or sources[0].get('sha256') != SOURCE_SHA256):
        raise ValueError('Plymouth official source or date missing from county file')
    towns = [p for p in data['precincts'] if p['name'] == TOWN_NAME]
    if len(towns) != 1:
        raise ValueError('Expected exactly one Plymouth town committee entry')
    seats = towns[0]['seats']
    if len(seats) != 45 or any(s['status'] != 'unknown' for s in seats):
        raise ValueError('Expected 45 Plymouth seats, all unknown')
    if data['coverage'] != 'partial':
        raise ValueError('Planning region coverage must remain partial')
    expected = sum(len(p['seats']) for p in data['precincts'])
    if data['totals']['seats'] != expected:
        raise ValueError('Planning region seat total does not match entries')
    print(json.dumps({'source': SOURCE_URL, 'town': 'Plymouth',
                      'authorized_seats': 45, 'endorsed_candidates': 40,
                      'occupancy_verified': False}))


if __name__ == '__main__':
    main()
