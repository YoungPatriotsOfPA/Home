#!/usr/bin/env python3
"""Cross-check Allegheny's 2026 committee write-in workbook without assigning seats.

Download the official workbook from the Internet Archive URL in this file, and
the county's precinct XML ZIP from WPRDC. Then run:
  python3 audit-allegheny-2026-writeins.py WRITEINS.xlsx DETAILXML.zip
Add --apply to attach vote evidence to the mapped seats without changing their
occupancy.

Requires openpyxl. Only names, office/precinct labels, and vote counts are read;
the workbook's addresses are neither printed nor copied to site data.

The June 8, 2026 Board of Elections certification minutes report 39 Republican
county committee write-in winners without names or precincts. The workbook has
41 uniquely mapped named vote recipients, so it cannot establish which 39 won:
https://www.alleghenycounty.us/files/assets/county/v/1/government/elections/documents/board-of-elections/2026/06-08-2026-boe-meeting-minutes.pdf
"""

import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

WORKBOOK_URL = ('https://web.archive.org/web/20261108004315id_/'
                'https://www.alleghenycounty.us/files/assets/county/v/13/'
                'government/elections/documents/candidates/2026-primary-write-in-results.xlsx')
WORKBOOK_SHA256 = 'd21bfbaded233efd8e2890881f14414000b3855380b1c52259f4bbc8dab75eb6'
DETAIL_URL = ('https://data.wprdc.org/dataset/ea85f4b5-0b95-41b8-86ee-f1e6d16fc409/'
              'resource/a956b1a0-cfb8-4188-8472-d096f83e38db/download/detailxml.zip')
DETAIL_SHA256 = 'a388f43c3f323cbc595481249cb3fac918792fbea10dcd4c18d9e881ade36a11'
COUNTY = Path(__file__).resolve().parents[2] / 'committee' / 'allegheny.json'


def check_hash(path, expected):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f'{path}: SHA-256 changed: {actual}')


def key(text):
    return re.sub(r'[^a-z0-9]', '', text.lower())


def main(workbook_path, detail_path, apply):
    check_hash(workbook_path, WORKBOOK_SHA256)
    check_hash(detail_path, DETAIL_SHA256)
    county = json.loads(COUNTY.read_text())
    precincts = {key(p['name']): p for p in county['precincts']}
    with zipfile.ZipFile(detail_path) as archive:
        contests = ET.fromstring(archive.read('detail.xml')).iter('Contest')
        contests = {key(c.get('text', '')): c for c in contests}
    sheet = load_workbook(workbook_path, read_only=True, data_only=True)['LOCAL REPUBLICAN COMMITTEE']
    headings = next(sheet.values)
    for col, label in ((0, 'FIRST NAME'), (1, 'LAST NAME'), (6, 'OFFICE TITLE'),
                       (7, 'OFFICE LOCATION'), (9, 'WARD'), (10, 'DISTRICT'),
                       (13, 'VOTE TOTAL'), (15, 'DATE MAILED'), (16, 'DATE FILED')):
        assert headings[col] == label, (col, headings[col])
    counts = Counter()
    seen = set()
    for row in list(sheet.values)[1:]:
        if not row[0] and not row[1]:
            continue
        office = row[6].removeprefix('County ')
        assert office in ('Committeeman', 'Committeewoman'), office
        ward, district = int(row[9]), int(row[10])
        place = row[7] + (f' Ward {ward}' if ward else '') + f' District {district}'
        precinct = precincts.get(key(place))
        if precinct is None and ward == 0 and district == 1:
            precinct = precincts.get(key(row[7]))
        assert precinct is not None, (row[7], ward, district)
        seat = next(s for s in precinct['seats'] if s['seat'] == office)
        # A later public precinct roster can establish occupancy independently.
        local_roster = any(s['url'] == seat.get('source_url') and s['type'] == 'roster' for s in county['sources'])
        assert seat['status'] == 'unknown' or (seat['status'] == 'filled' and local_roster), (
            precinct['name'], office, seat)
        identity = (precinct['name'], office)
        assert identity not in seen, identity
        seen.add(identity)
        contest = contests[key(f"REP County {office} {precinct['name']}")]
        choices = [(c.get('text'), int(c.get('totalVotes'))) for c in contest.findall('Choice')]
        write_in_total = sum(v for name, v in choices if name == 'Write-in')
        ballot_max = max((v for name, v in choices if name != 'Write-in'), default=0)
        named_votes = int(row[13])
        assert 0 < named_votes <= write_in_total, (identity, named_votes, write_in_total)
        assert named_votes > ballot_max, (identity, named_votes, ballot_max)
        counts['named_recipients'] += 1
        counts['dated_filing' if row[16] else 'no_dated_filing'] += 1
        seat['write_in'] = {
            'votes': named_votes,
            'filing_date_recorded': bool(row[16]),
            'source_url': WORKBOOK_URL,
            'checked_at': '2026-12-01',
        }
    assert counts == {'named_recipients': 41, 'dated_filing': 32, 'no_dated_filing': 9}, counts
    if apply:
        COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    print(f"Allegheny: {counts['named_recipients']} uniquely mapped write-in recipients; "
          f"{counts['dated_filing']} dated filings, {counts['no_dated_filing']} undated; "
          '39 Republican committee write-in winners in the BOE certification minutes, '
          'not individually identified there. The workbook does not define DATE FILED; '
          'no statuses changed.')


if __name__ == '__main__':
    if sys.argv[3:] not in ([], ['--apply']) or len(sys.argv) < 3:
        raise SystemExit(f'Usage: {Path(sys.argv[0]).name} WRITEINS.xlsx DETAILXML.zip [--apply]')
    main(Path(sys.argv[1]), Path(sys.argv[2]), apply='--apply' in sys.argv)
