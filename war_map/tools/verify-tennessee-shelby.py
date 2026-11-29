#!/usr/bin/env python3
"""Verify Shelby TN CEC allocation from pinned public snapshots.

Usage: python3 -I war_map/tools/verify-tennessee-shelby.py bylaws.pdf county-districts.pdf 2026-notice.pdf county-roster.html state-sec.html
"""
import hashlib
import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOUSE = (83, 84, 85, 86, 87, 88, 91, 93, 95, 96, 97, 98, 99)

class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, value):
        if value.strip():
            self.parts.append(value.strip())

def html_text(path):
    parser = VisibleText()
    parser.feed(Path(path).read_text())
    return re.sub(r'\s+', ' ', ' | '.join(parser.parts))

def pdf_text(path):
    return re.sub(r'\s+', ' ', subprocess.check_output(['pdftotext', '-layout', path, '-'], text=True))

def main(paths):
    d = json.loads((ROOT / 'states/tn/committee/shelby-county.json').read_text())
    if len(paths) != 5:
        raise ValueError('Need bylaws, county district directory, 2026 notice, county roster HTML, state SEC HTML')
    for path, source in zip(paths, d['sources']):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(f'Pinned source changed: {source["title"]}')
    rules = pdf_text(paths[0])
    for phrase in ('July 23, 2025', 'District Representatives shall be elected', 'each Tennessee House legislative district', 'Members of the State Executive Committee representing Shelby County'):
        if phrase not in rules:
            raise ValueError(f'Bylaw allocation phrase missing: {phrase}')
    district_text = pdf_text(paths[1])
    notice_text = pdf_text(paths[2])
    county_roster = html_text(paths[3])
    state_sec = html_text(paths[4])
    for district in HOUSE:
        if f'District {district}' not in district_text or f'District {district}' not in notice_text or str(district) not in county_roster:
            raise ValueError(f'House District {district} absent from a district or roster source')
    for district in range(29, 34):
        if f'District {district}' not in district_text or f'District {district}' not in state_sec:
            raise ValueError(f'SEC District {district} absent from a source')
    for person, district in (('Terry Roland',29),('Melanie Mosley',29),('Tim Beacham',30),('Randy Hendon',31),('Peggy Larkin',31),('Lee Mills',32),('Charlotte Kelley',32),('Dewayne Jackson',33)):
        if not re.search(re.escape(person) + r'\s*\|\s*District ' + str(district), state_sec):
            raise ValueError(f'State SEC roster entry missing: {person}, District {district}')
    for district in (30,33):
        if not re.search(r'Vacant\s*\|\s*District ' + str(district), state_sec):
            raise ValueError(f'State SEC roster vacancy missing: District {district}')
    for name in ('Rachel Wall','Todd Payne','Lisa Arnold','Randy Hendon','Bethany Schmidt','Robbert Hubbard','David Sink','Sharon Ohsfelt','Lorrie Williams'):
        if name not in county_roster:
            raise ValueError(f'County officer missing: {name}')
    if d['coverage'] != 'full' or d['totals'] != {'precincts':1,'seats':35,'filled':30,'empty':2,'empty_no_filer':0,'unknown':3}:
        raise ValueError('Shelby CEC totals or coverage changed')
    print('Shelby TN: 35 bylaw voting positions, 13 House districts, 5 SEC districts; source snapshots match')

if __name__ == '__main__':
    main(sys.argv[1:])
