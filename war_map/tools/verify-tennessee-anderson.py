#!/usr/bin/env python3
"""Verify Anderson TN's partial CEC inventory against pinned public snapshots.

Usage: python3 -I war_map/tools/verify-tennessee-anderson.py leadership.html minutes.pdf state-sec.html
"""
import hashlib
import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, value):
        if value.strip():
            self.parts.append(value.strip())


def html_text(path):
    parser = VisibleText()
    parser.feed(path.read_text())
    return re.sub(r'\s+', ' ', ' '.join(parser.parts))


def main(paths):
    if len(paths) != 3:
        raise ValueError('Need leadership HTML, September 2025 minutes PDF, and state SEC HTML')
    paths = list(map(Path, paths))
    data = json.loads((ROOT / 'states/tn/committee/anderson-county.json').read_text())
    for path, source in zip(paths, data['sources'][:3]):
        if hashlib.sha256(path.read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(f'Pinned source changed: {source["title"]}')
    roster = html_text(paths[0])
    expected_officers = (
        ('Chair', 'Zach Farrar', 'GOP Chairman'),
        ('Vice Chair', 'Wendy Maness', 'Vice Chairwoman'),
        ('Secretary', 'Joey Smith', 'Secretary'),
        ('Treasurer', 'Shannon Gray', 'Treasurer'),
        ('Vice Treasurer', 'Michael Foster', 'Vice Treasurer'),
    )
    for seat, name, title in expected_officers:
        listed = next((s for s in data['precincts'][0]['seats'] if s['seat'] == seat), None)
        if listed != {'seat': seat, 'status': 'filled', 'holder': name,
                      'source_url': data['sources'][0]['url'], 'source_checked_at': data['checked_at']}:
            raise ValueError(f'County seat does not match sourced officer: {seat}')
        if not re.search(re.escape(name) + r'.{0,160}' + re.escape(title), roster):
            raise ValueError(f'Local officer missing: {name}, {title}')
    minutes = subprocess.check_output(['pdftotext', '-layout', str(paths[1]), '-'], text=True)
    if not re.search(r'bylaws were rejected by the state party and a template', minutes, re.I):
        raise ValueError('Bylaw rejection context missing from minutes')
    sec = html_text(paths[2])
    for name in ('Zach Farrar', 'Sherri Garrett'):
        if name not in sec:
            raise ValueError(f'Current state SEC member missing: {name}')
    if 'Terry Frank' not in roster or 'Tim Hutchison' not in roster:
        raise ValueError('County/state SEC roster discrepancy not reproduced')
    expected = {'precincts': 1, 'seats': 5, 'filled': 5, 'empty': 0, 'empty_no_filer': 0, 'unknown': 0}
    if data['coverage'] != 'partial' or data['totals'] != expected:
        raise ValueError('Anderson coverage or totals changed')
    print('Anderson TN: five named local officers verified; full capacity remains unverified')


if __name__ == '__main__':
    main(sys.argv[1:])
