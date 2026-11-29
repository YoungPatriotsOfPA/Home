#!/usr/bin/env python3
"""Check Bradley TN partial CEC roster against pinned party HTML snapshots.

Usage: python3 -I war_map/tools/verify-tennessee-bradley.py officers.html bylaws.html
"""
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, text):
        if text.strip():
            self.parts.append(text.strip())

def clean(path):
    parser = Text()
    parser.feed(Path(path).read_text())
    return re.sub(r'\s+', ' ', ' | '.join(parser.parts))

def main(paths):
    if len(paths) != 2:
        raise ValueError('Need party officer HTML and county bylaw HTML snapshots')
    data = json.loads((ROOT / 'states/tn/committee/bradley-county.json').read_text())
    for path, source in zip(paths, data['sources']):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(f'Pinned source changed: {source["title"]}')
    roster, rules = map(clean, paths)
    officers = (
        ('Chair', 'Hunter Shamblin', 'Hunter Shamblin, Chairman'),
        ('Vice Chair', 'Gayla Miller', 'Gayla Miller, Vice Chairman'),
        ('Secretary', 'David Crane', 'David Crane, Secretary'),
        ('Vice Secretary', 'Mark Hall', 'Mark Hall, Vice Secretary'),
        ('Treasurer', 'David Benton', 'David Benton, Treasurer'),
        ('Vice Treasurer', 'Troy Weathers', 'Troy Weathers, Vice Treasurer'),
        ('Immediate Past Chair', 'Emily Beaty', 'Immediate Past Chairman, Emily Beaty'),
    )
    for seat, name, entry in officers:
        if entry not in roster:
            raise ValueError(f'Officer entry missing: {entry}')
        listed = next((s for s in data['precincts'][0]['seats'] if s['seat'] == seat), None)
        if listed != {'seat': seat, 'status': 'filled', 'holder': name,
                      'source_url': data['sources'][0]['url'], 'source_checked_at': data['checked_at']}:
            raise ValueError(f'County seat does not match sourced officer: {seat}')
    for phrase in ('immediate two past County Chairs','Revised September, 2021'):
        if phrase not in rules:
            raise ValueError(f'Older county bylaw context missing: {phrase}')
    if data['coverage'] != 'partial' or data['totals'] != {'precincts':1,'seats':7,'filled':7,'empty':0,'empty_no_filer':0,'unknown':0}:
        raise ValueError('Bradley totals or partial coverage changed')
    print('Bradley TN: seven named roles match pinned party pages; capacity remains partial')

if __name__ == '__main__':
    main(sys.argv[1:])
