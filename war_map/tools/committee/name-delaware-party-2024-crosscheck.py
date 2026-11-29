#!/usr/bin/env python3
"""Name three Delaware PA seats where party rosters and sex-specific 2024 results agree.

Usage: python3 -I war_map/tools/committee/name-delaware-party-2024-crosscheck.py RESULTS.pdf BETHEL.html CONCORD.html [--write]
The county PDF and local GOP page editions are SHA-pinned for reproducibility.
"""

import argparse
import hashlib
import html
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/delaware.json'
RESULTS_URL = 'https://www.delcopa.gov/sites/default/files/2025-07/Write-in%20Cumulative%20Results%20with%20Aliases-5-1-2024%2004-55-31%20PM.pdf'
BETHEL_URL = 'https://www.betheltownshiprepublicanparty.com/committee-people'
CONCORD_URL = 'https://www.concordrepublicans.com/our-team'
HASHES = (
    '321370514e14e50703e9185008db60c14f14458c8777cf4a17f82712b66951a1',
    '7b224c8b19696faac7f9f5d0f693ac3078e8d48c9149ff870fc8cae167266588',
    '9bf7f58ae03aaba980bd013de111cbed39ce97c3241a5b61b0ed107b6f8fe1fb',
)
CHECKED = '2026-11-28'


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        if data.strip():
            self.parts.append(data.strip())


def visible(path):
    parser = VisibleText()
    parser.feed(path.read_text())
    return html.unescape(' '.join(parser.parts))


def verify(paths):
    for path, expected in zip(paths, HASHES):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'{path}: source edition changed; review before import')
    report = subprocess.check_output(['pdftotext', '-layout', str(paths[0]), '-'], text=True)
    contests = (
        ('Committeewoman, Bethel Township Precinct 1', 'Stephanie Toth', 49),
        ('Committeeman, Concord Township Precinct 10', 'James Hunt', 22),
        ('Committeewoman, Concord Township Precinct 10', 'Margaret Brown', 30),
    )
    for title, name, votes in contests:
        section = report.split(title + ' - Republican Party', 1)[1].split('Unresolved write-in votes:', 1)[0]
        if not re.search(rf'^{re.escape(name)} \(W\)\s+{votes}\b', section, re.M):
            raise ValueError(f'{title}: expected result not found')
    bethel, concord = visible(paths[1]), visible(paths[2])
    if not re.search(r'Precinct 1\b.{0,250}Committee person:\s*Stephanie Toth\b', bethel, re.S):
        raise ValueError('Bethel Precinct 1 roster name not found')
    if not re.search(r'CONCORD 10\b.{0,180}Margaret Brown\b.{0,100}James Hunt Jr\.', concord, re.S):
        raise ValueError('Concord 10 roster names not found')


def update(doc):
    if doc['county'] != 'Delaware' or doc['totals']['seats'] != 856:
        raise ValueError('Delaware base inventory changed')
    sources = {source['url']: source for source in doc['sources']}
    if not all(url in sources for url in (RESULTS_URL, BETHEL_URL, CONCORD_URL)):
        raise ValueError('County record missing source URLs')
    for url, digest in zip((RESULTS_URL, BETHEL_URL, CONCORD_URL), HASHES):
        sources[url]['sha256'] = digest
    precincts = {p['name']: p for p in doc['precincts']}
    matches = (
        ('Bethel Township Precinct 1', 'Committeewoman', 'Stephanie Toth', BETHEL_URL),
        ('Concord Township Precinct 10', 'Committeeman', 'James Hunt Jr.', CONCORD_URL),
        ('Concord Township Precinct 10', 'Committeewoman', 'Margaret Brown', CONCORD_URL),
    )
    added = 0
    for unit, role, name, url in matches:
        seat = next(s for s in precincts[unit]['seats'] if s['seat'] == role)
        if seat['status'] != 'filled' or seat.get('holder') not in (None, name):
            raise ValueError(f'{unit} {role}: existing evidence conflicts')
        added += not bool(seat.get('holder'))
        seat.update(holder=name, source_url=url, source_checked_at=CHECKED)
    doc['checked_at'] = CHECKED
    sentence = (' Three previously unnamed Bethel 1 and Concord 10 members are named '
                'where the local GOP roster agrees with the same precinct and gender-labeled '
                '2024 county result. The result PDF says unofficial; the live party pages '
                'were checked November 28, 2026 and are undated. Other roster names cannot '
                'be assigned to gender-labeled seats from these sources.')
    if sentence not in doc['notes']:
        doc['notes'] += sentence
    return doc, added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('bethel', type=Path)
    parser.add_argument('concord', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify((args.results, args.bethel, args.concord))
    doc, added = update(json.loads(COUNTY.read_text()))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n')
    print(f'Delaware: {added} already-filled seats named from cross-checked rosters')


if __name__ == '__main__':
    main()
