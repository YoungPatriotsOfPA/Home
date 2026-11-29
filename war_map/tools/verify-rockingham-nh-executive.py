#!/usr/bin/env python3
"""Verify the 2025-2026 Rockingham NH GOP board without assigning its members to apportioned seats."""

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/nh/committee/rockingham-county.json'
ABOUT_HASH = '41fee280b5cd55737f2da492a72846cc52054bee1d5a31b9477370dafb50d3ea'
BYLAWS_HASH = '127995f880e41ff52656593cd4b2600eda1acacc55c7d7ecc8f1fd50b0e048f3'
ROLES = [
    ('Srinivasan “Ravi” Ravikumar', 'Chairman'),
    ('Peter Torosian', 'Vice Chair'),
    ('Bill Smith', 'Treasurer'),
    ('Cynthia Finn', 'Secretary'),
    ('Pam Skinner', 'Assistant Secretary'),
    ('Jim Scamman', 'Interim Area 1 Chair'),
    ('Mary Bartel', 'Area 2 Chair'),
    ('Jim Michaud', 'Area 3 Chair'),
]


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, value):
        if value.strip():
            self.parts.append(value.strip())


def read_html(path, expected_hash):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError(f'Public source snapshot changed: {path}')
    parser = Text()
    parser.feed(raw.decode('utf-8'))
    return ' '.join(parser.parts)


def verify(about_path, bylaws_path):
    about = read_html(about_path, ABOUT_HASH)
    bylaws = read_html(bylaws_path, BYLAWS_HASH)
    board = about.split('2025-2026 Executive Board', 1)[1].split('Sign up for updates', 1)[0]
    cursor = 0
    for name, role in ROLES:
        at = board.find(f'{name} {role}', cursor)
        if at < cursor:
            raise ValueError(f'Current board entry missing or out of order: {name}, {role}')
        cursor = at + len(name) + len(role) + 1
    if 'eight (8) members' not in bylaws or 'RCRC Membership adopted these Bylaws on November 24, 2025' not in bylaws:
        raise ValueError('Bylaw board size or adoption date changed')
    doc = json.loads(COUNTY.read_text())
    if doc['coverage'] != 'partial' or doc['totals'] != {
        'precincts': 2, 'seats': 99, 'filled': 0, 'empty': 0,
        'empty_no_filer': 0, 'unknown': 99,
    }:
        raise ValueError('Apportioned seat inventory changed; review possible overlap')
    if doc['executive_board'] != [{'name': name, 'role': role} for name, role in ROLES]:
        raise ValueError('Recorded executive board differs from source')
    print('Rockingham NH: eight current board roles verified; 99 apportioned seat occupants remain unknown')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: verify-rockingham-nh-executive.py ABOUT.html BYLAWS.html')
    verify(sys.argv[1], sys.argv[2])
