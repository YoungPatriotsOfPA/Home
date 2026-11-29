#!/usr/bin/env python3
"""Verify Hamilton TN CEC positions against pinned party bylaws and rosters.

Usage: python3 -I war_map/tools/verify-tennessee-hamilton.py BYLAWS.pdf COUNTY.html STATE.html
"""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/tn/committee/hamilton-county.json'


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def html_text(path):
    parser = Text()
    parser.feed(Path(path).read_text())
    return ' '.join(parser.parts)


def verify(bylaws, county, state):
    doc = json.loads(COUNTY.read_text())
    for path, source in zip((bylaws, county, state), doc['sources'], strict=True):
        actual = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        if actual != source['sha256']:
            raise ValueError(f'{path}: source bytes changed; review before updating counts')
    rules = subprocess.check_output(['pdftotext', '-layout', bylaws, '-'], text=True)
    if 'The four State Executive Committee (SEC) members representing Hamilton County' not in rules:
        raise ValueError('Four SEC positions not found in bylaws')
    for phrase in ('First Vice Chair', 'Second Vice Chair', 'Third Vice Chair',
                   'Vice Secretary', 'Vice Treasurer', 'Immediate Past HCGOP Chair',
                   'President of one Hamilton County Tennessee Federated Republican Women club',
                   'Chair of the Hamilton County Young Republicans'):
        if phrase not in rules:
            raise ValueError(f'Bylaw role missing: {phrase}')
    local = html_text(county)
    names = ('Gail Greene', 'Brett Lane', 'Sterling DuPre', 'Dari Owens',
             'Anne Lowery', 'Maria Wagner', 'Kimberly Fiorello', 'Tonya Miller',
             'Ken Meyer', 'Emily Goldberg', 'Derek Greene', 'Jane Armstrong',
             'Mary Francis Hoots', 'Kimberley Evans')
    for name in names:
        if name not in local:
            raise ValueError(f'Local roster no longer names {name}')
    sec = html_text(state)
    for name in names[8:12]:
        if name not in sec:
            raise ValueError(f'State SEC roster no longer names {name}')
    seats = doc['precincts'][0]['seats']
    if len(doc['precincts']) != 1 or len(seats) != 15:
        raise ValueError('Hamilton voting position allocation changed')
    if [seat['status'] for seat in seats] != ['filled'] * 14 + ['unknown']:
        raise ValueError('Hamilton occupancy count changed')
    if doc['coverage'] != 'full' or doc['totals'] != dict(precincts=1, seats=15,
        filled=14, empty=0, empty_no_filer=0, unknown=1):
        raise ValueError('Hamilton county totals or coverage changed')
    print('Hamilton TN: 15 voting positions, 14 party-listed occupants, past-chair status unknown')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    verify(*sys.argv[1:])
