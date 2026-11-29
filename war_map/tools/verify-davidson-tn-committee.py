#!/usr/bin/env python3
"""Verify Davidson's current CEC inventory against saved public source snapshots.

Usage: python3 -I war_map/tools/verify-davidson-tn-committee.py \
  <county-bylaws.pdf> <election-calendar.pdf> <county-about-visible-text.txt> <state-sec.html>

The county site renders its roster in JavaScript. Save the visible text of
https://gopnashville.org/about#committee, not its empty HTML shell.
"""

import argparse
import hashlib
import html
import json
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/tn/committee/davidson-county.json'
BYLAWS_SHA = '4b85ffdb34c80702c83d2f0da638f3d570f28eea708396449f5c277ea66c2090'
CALENDAR_SHA = 'eca10d59a8e947f35b06b166fc851680f568992e53daeee202bcd41c1030d7e7'
STATE_SHA = '0840f0cb11de024063127bd502670cd2ea5d2b871ef0f159629bf10d1283ad4d'
LOCAL_URL = 'https://gopnashville.org/about#committee'
STATE_URL = 'https://tngop.org/state-executive-committee'


def checked(path, expected):
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        raise ValueError(f'{path}: source changed ({actual})')
    return raw


def pdf_text(path, sha):
    checked(path, sha)
    return ' '.join(subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True).split())


def sec_blocks(markup):
    matches = re.findall(r'<h3[^>]*>(.*?)</h3>\s*<p[^>]*>(.*?)</p>', markup, re.S)
    return [(html.unescape(re.sub(r'<[^>]+>', '', a)).strip(),
             html.unescape(re.sub(r'<[^>]+>', ' ', b)).strip()) for a, b in matches]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bylaws_pdf', 'calendar_pdf', 'county_roster_text', 'state_sec_html'):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    bylaws = pdf_text(a.bylaws_pdf, BYLAWS_SHA)
    calendar = pdf_text(a.calendar_pdf, CALENDAR_SHA)
    local = a.county_roster_text.read_text()
    state = checked(a.state_sec_html, STATE_SHA).decode('utf-8')
    if 'Adopted July 22, 2025' not in bylaws or \
       'The office positions for the five Regional Vice-Chairs will become effective' not in bylaws or \
       'set to take place in 2027, and not before.' not in bylaws:
        raise ValueError('Bylaws adoption date or regional-seat effective date changed')
    if 'State Executive Committee (Senate Districts 17, 19, 20, 21)' not in calendar:
        raise ValueError('County calendar no longer confirms four SEC districts')
    for name in ('Johnny Ellis', 'Spencer Anastasio', 'Diana DeVille', 'Wendy Rampy',
                 'Steve Farina', 'Kippi Braswell', 'Meredith Miller', 'Janet Barcroft'):
        if name not in local:
            raise ValueError(f'County leadership page missing {name}')
    expected_sec = {
        (17, 'Committeeman'): 'Brad Lytle', (17, 'Committeewoman'): 'Terri Nicholson',
        (19, 'Committeeman'): 'Steve Brubaker', (19, 'Committeewoman'): None,
        (20, 'Committeeman'): 'Ron McDow', (20, 'Committeewoman'): 'Lulu Elam',
        (21, 'Committeeman'): None, (21, 'Committeewoman'): 'LaRawn Scaife Rhea',
    }
    blocks = sec_blocks(state)
    for (district, sex), name in expected_sec.items():
        who = name or 'Vacant'
        if not any(who == title and f'District {district}' in body and
                   (name or sex in body) for title, body in blocks):
            raise ValueError(f'State SEC roster changed: District {district} {sex}')
    doc = json.loads(COUNTY.read_text())
    if doc['totals'] != {'precincts': 1, 'seats': 18, 'filled': 12, 'empty': 2,
                         'empty_no_filer': 0, 'unknown': 4} or doc['coverage'] != 'full':
        raise ValueError('Davidson totals or coverage changed')
    seats = {s['seat']: s for s in doc['precincts'][0]['seats']}
    if len(seats) != 18 or any('regional vice-chairperson' in x.lower() for x in seats):
        raise ValueError('Future regional positions were counted in the current CEC')
    for (district, sex), name in expected_sec.items():
        role = f'State Executive Committee District {district} {sex}'
        row = seats[role]
        if row['status'] != ('filled' if name else 'empty') or row.get('holder') != name or \
           row.get('source_url') != STATE_URL:
            raise ValueError(f'County file differs from SEC source: {role}')
    for role, name in [('Chairperson', 'Johnny Ellis'), ('Second Vice-Chairperson', 'Spencer Anastasio'),
                       ('Recording Secretary', 'Diana DeVille'), ('Vice-Treasurer', 'Wendy Rampy'),
                       ('Nashville Young Republicans Chairperson', 'Meredith Miller'),
                       ('Nashville Republican Women President', 'Janet Barcroft')]:
        if seats[role].get('holder') != name or seats[role].get('source_url') != LOCAL_URL:
            raise ValueError(f'County file differs from local roster: {role}')
    print('Davidson: 18 current CEC roles; 2027 regional positions excluded; SEC status verified')


if __name__ == '__main__':
    main()
