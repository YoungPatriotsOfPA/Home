#!/usr/bin/env python3
"""Verify Chester Area 1 GOP's West Nantmeal roster against a saved party page.

Usage: python3 -I war_map/tools/committee/import-chester-area1-roster.py PAGE.html RESULTS.pdf
Refresh the page and its pinned hash before rerunning after an election or party update.
The party page proves one currently listed member in the previously unknown
West Nantmeal seat; it does not establish any other unknown seat's occupant.
"""

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/chester.json'
URL = 'https://www.chescoarea1gop.com/'
SHA256 = 'd1d61eda246766894aab6049ee3cfe499ff29e5da5429a3585fdee6e11ddfb3e'
RESULTS_SHA256 = 'cd94b91d096a187bc1590355a9e1b6a294dba7be704944f30c89baebc52f8b0b'
CHECKED = '2026-11-28'


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, value):
        self.parts.append(value)


def build(snapshot, results):
    raw = snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError('Area 1 roster changed; inspect and refresh the source check')
    parser = Visible()
    parser.feed(raw.decode('utf-8', errors='replace'))
    visible = ' '.join(' '.join(parser.parts).split())
    if 'Jim Subach, West Nantmeal Committee Person' not in visible:
        raise ValueError('Jim Subach is no longer listed for West Nantmeal')
    if 'Steven Phillips, West Nantmeal Committee Person' not in visible:
        raise ValueError('The existing West Nantmeal member is not confirmed on the page')
    if hashlib.sha256(results.read_bytes()).hexdigest() != RESULTS_SHA256:
        raise ValueError('Official 2026 result changed; inspect before reimporting')
    result_text = subprocess.check_output(['pdftotext', '-layout', str(results), '-'], text=True)
    section = result_text.split('REP Republican County Committee Member 380 W Nantmeal\n', 1)
    if len(section) != 2:
        raise ValueError('West Nantmeal contest absent from official result')
    section = section[1].split('REP Republican County Committee Member ', 1)[0]
    if not (re.search(r'Vote For 2', section)
            and re.search(r'Steve Phillips\s+135\s+', section)
            and re.search(r'Write-In: James Gregory Subach\s+79\s+', section)):
        raise ValueError('West Nantmeal candidate totals changed')

    doc = json.loads(COUNTY.read_text())
    precinct = next(p for p in doc['precincts'] if p['name'] == '380 W Nantmeal')
    seats = precinct['seats']
    if len(seats) != 2 or seats[0]['status'] != 'filled' or seats[0].get('holder') != 'Steve Phillips':
        raise ValueError('Existing first West Nantmeal seat changed')
    second = seats[1]
    if second['status'] not in ('unknown', 'filled') or second.get('holder') not in (None, 'Jim Subach'):
        raise ValueError('Existing second West Nantmeal seat requires manual review')
    second.update({'status': 'filled', 'holder': 'Jim Subach',
                   'source_url': URL, 'source_checked_at': CHECKED})
    doc['checked_at'] = CHECKED
    doc['sources'] = [source for source in doc['sources'] if source['url'] != URL] + [{
        'url': URL,
        'title': 'Chester Area 1 GOP current committee people: Jim Subach and Steven Phillips, West Nantmeal',
        'type': 'roster', 'as_of': CHECKED, 'sha256': SHA256,
    }]
    for status in ('filled', 'empty', 'empty_no_filer', 'unknown'):
        doc['totals'][status] = sum(
            seat['status'] == status for unit in doc['precincts'] for seat in unit['seats']
        )
    notes = doc['notes']
    # Replace any earlier version of this source note instead of appending on reruns.
    for marker in (' The Area 1 party page checked November 28, 2026',
                   ' The official June 2026 result reports 79 votes for James Gregory Subach'):
        notes = notes.split(marker, 1)[0]
    notes = re.sub(
        r'(Unknown = an open seat that write-in votes could have filled )\(\d+ seats\)',
        lambda match: f'{match.group(1)}({doc["totals"]["unknown"]} seats)', notes,
        count=1,
    )
    notes = notes.replace(
        'but write-in winners are kept unknown because no county list confirms who qualified or accepted.',
        'but write-in recipients remain unknown unless a current party roster independently confirms membership.',
    ).replace(
        'named write-ins are never used).',
        'named write-ins are used only when current party membership is independently confirmed).',
    )
    caveat = ('The official June 2026 result reports 79 votes for James Gregory Subach as a West Nantmeal write-in. The Area 1 party page checked November 28, 2026 separately lists Jim Subach and Steven Phillips as West Nantmeal committee people, so the previously unknown second West Nantmeal seat is now marked filled at that page check. The party page is undated; subsequent changes are not captured.')
    doc['notes'] = notes + ' ' + caveat
    return doc


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: import-chester-area1-roster.py PAGE.html RESULTS.pdf')
    result = build(Path(sys.argv[1]), Path(sys.argv[2]))
    COUNTY.write_text(json.dumps(result, indent=1) + '\n')
    print('Chester: West Nantmeal second committee seat verified filled by current party page')
