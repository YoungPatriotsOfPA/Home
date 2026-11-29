#!/usr/bin/env python3
"""Reconcile Crawford's certified 2026 local committee result with its map.

Usage: python3 -I war_map/tools/committee/import-crawford-certified-local.py <official-local-results.pdf>
The source edition is pinned; inspect a changed certificate before updating it.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'committee/crawford.json'
SOURCE_URL = 'https://crawfordcountypa.net/wp-content/uploads/2026/02/final-signing-Republican-Local-Races.pdf'
SOURCE_SHA = '413f7c0f423a3f05dfcf22ff9c4ae96f1ca23fb6e8b1dec02cd4c072b432e608'
WINNERS = {
    'Blooming Valley Boro': [('Bonnie Zilhaver', 9), ('Charley Zilhaver', 9)],
    'West Fallowfield Twp': [('Diane Helbig', 8)],
}
EMPTY = 'Conneautville Boro'


def certificate_rows(path):
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    assert 'General Certificate of Result' in text and 'May 19, 2026' in text
    pages = {}
    for page in text.split('\f'):
        title = re.search(r'RESULTS OF VOTES CAST IN\s+([^\n]+)', page)
        if title:
            name = title.group(1).strip()
            assert name not in pages
            pages[name] = page
    assert len(pages) == 61, f'Expected all 61 Crawford precinct certificates, found {len(pages)}'
    return pages


def result_lines(page):
    rows = re.findall(
        r'^\s*(?:LOCAL REPUBLICAN|COMMITTEE PEOPLE|Four Year Term)\s+'
        r'(.+?)\s+(\d+)\s+(\d+)\s+(\d+)\s*$',
        page, flags=re.M)
    assert rows
    return [(name.strip(), int(total)) for name, _, _, total in rows]


def main(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == SOURCE_SHA, 'Certified PDF changed; review it first'
    pages = certificate_rows(path)
    doc = json.loads(TARGET.read_text())
    assert doc['totals']['seats'] == 122
    assert len(doc['precincts']) == 61
    by_name = {p['name']: p for p in doc['precincts']}
    for name, winners in WINNERS.items():
        rows = result_lines(pages[name])
        assert sorted((n, v) for n, v in rows if n != 'SCATTERED') == sorted(winners), name
        assert len(by_name[name]['seats']) == 2
        for seat, (holder, _) in zip(by_name[name]['seats'], winners):
            assert seat['status'] in ('unknown', 'filled')
            assert seat.get('holder', holder) == holder
            seat.update(status='filled', holder=holder, source_url=SOURCE_URL,
                        source_checked_at='2026-11-28')
    assert result_lines(pages[EMPTY]) == [('SCATTERED', 0)]
    assert len(by_name[EMPTY]['seats']) == 2
    for seat in by_name[EMPTY]['seats']:
        assert seat['status'] in ('unknown', 'empty')
        assert 'holder' not in seat
        seat.update(status='empty', source_url=SOURCE_URL, source_checked_at='2026-11-28')

    # The previously named ballot candidates are all represented in the same
    # certificate; only the three additional names above change seat status.
    names = []
    for page in pages.values():
        names.extend(name for name, _ in result_lines(page) if name != 'SCATTERED')
    assert len(names) == 15 and len(set(names)) == 15
    assert sum(s['status'] == 'filled' for p in doc['precincts'] for s in p['seats']) == 15
    assert sum(s['status'] == 'empty' for p in doc['precincts'] for s in p['seats']) == 2
    doc['totals'] = {'precincts': 61, 'seats': 122, 'filled': 15, 'empty': 2,
                     'empty_no_filer': 0, 'unknown': 105}
    doc['checked_at'] = '2026-11-28'
    if not any(source['url'] == SOURCE_URL for source in doc['sources']):
        doc['sources'].append({
            'url': SOURCE_URL,
            'title': 'Crawford County General Certificate of Result, 2026 Republican primary local races; names three write-in committee winners and records zero votes in Conneautville Borough',
            'type': 'results', 'as_of': '2026-06-04', 'sha256': SOURCE_SHA,
        })
    doc['notes'] = (
        "Crawford elects two Republican committee people per precinct without gender distinction for four-year terms. "
        "The official 2026 primary certificate names 15 winners, including three write-ins in Blooming Valley Borough and West Fallowfield Township; those 15 positions are classified filled as of the election. "
        "Conneautville Borough's certificate records no named candidate and zero scattered write-in votes, so its two positions are classified empty as of the election. "
        "Other precincts with scattered write-in votes have unknown remaining occupancy because the certificate does not identify a winner for those votes. "
        "Later appointments or resignations are not verified."
    )
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Crawford: 15 filled, 2 empty, 105 unknown of 122')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: import-crawford-certified-local.py <official-local-results.pdf>'
    main(Path(sys.argv[1]))
