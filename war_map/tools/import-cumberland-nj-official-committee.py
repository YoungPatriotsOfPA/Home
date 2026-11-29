#!/usr/bin/env python3
"""Refresh Cumberland NJ committee seats from the clerk's official 2026 summary.

Usage: python3 -I war_map/tools/import-cumberland-nj-official-committee.py REPORT.pdf
The source edition is pinned. Review a new certified edition before changing
the digest or applying the logic to a later election. Write-ins without a
separate accepted-winner record leave the remaining seat unknown.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/nj/committee/cumberland-county.json'
URL = 'https://cumberlandcountyclerknj.gov/wp-content/uploads/2026/07/Summary-Report-2-Column-OFFICIAL-RESULTS-PRIMARY-2026.pdf'
INDEX_URL = 'https://cumberlandcountyclerknj.gov/election-information/election-results/'
SHA256 = '2179188b22c56f7cf2c9a1d005f6720d097f3f9649800d53019405924b789601'
CHECKED_AT = '2026-11-28'


def contests(text):
    lines = text.splitlines()
    starts = [
        (i, line.split(' - MEMBERS OF COUNTY')[0].split('\f')[-1].replace('Summary Report', '').strip())
        for i, line in enumerate(lines) if ' - MEMBERS OF COUNTY' in line
    ]
    assert len(starts) == len({name for _, name in starts}) == 92
    found = {}
    for start, name in starts:
        end = next((i for i in range(start + 1, len(lines))
                    if re.fullmatch(r'Total\s+\d+', lines[i].strip())), None)
        assert end is not None, f'Missing contest total: {name}'
        block = lines[start + 1:end + 1]
        assert 'Vote For 2' in block, name
        entries = []
        for line in block:
            match = re.fullmatch(r'(.+?)\s+(\d+)\s+\d+\.\d+%', line.strip())
            if match and match.group(1) != 'Write-in':
                entries.append((match.group(1), int(match.group(2))))
        assert sum(votes for _, votes in entries) == int(block[-1].split()[-1]), name
        ballot = [(label.removeprefix('REP - '), votes) for label, votes in entries
                  if label.startswith('REP - ')]
        writeins = [(label, votes) for label, votes in entries if not label.startswith('REP - ')]
        assert len(ballot) <= 2, name
        found[name] = (ballot, writeins)
    return found


def classify(ballot, writeins):
    positive = sorted((votes for _, votes in ballot + writeins if votes > 0), reverse=True)
    third = positive[2] if len(positive) > 2 else 0
    certain = [(name, votes) for name, votes in ballot if votes > 0 and votes > third]
    certain.sort(key=lambda item: (-item[1], item[0]))
    statuses = [
        {'seat': f'Member {i + 1}', 'status': 'filled', 'holder': name,
         'source_url': URL, 'source_checked_at': CHECKED_AT}
        for i, (name, _) in enumerate(certain)
    ]
    residual = 'unknown' if any(votes > 0 for _, votes in writeins) else 'empty'
    statuses.extend({'seat': f'Member {i + 1}', 'status': residual,
                     **({'source_url': URL, 'source_checked_at': CHECKED_AT} if residual == 'empty' else {})}
                    for i in range(len(statuses), 2))
    assert len(statuses) == 2
    return statuses


def main(pdf):
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == SHA256, 'Official report changed'
    text = subprocess.check_output(['pdftotext', '-raw', str(pdf), '-'], text=True)
    assert 'Cumberland County 2026 June Primary' in text and 'June 2, 2026' in text
    parsed = contests(text)
    doc = json.loads(TARGET.read_text())
    names = {row['name'] for row in doc['precincts']}
    assert names == set(parsed) and len(doc['precincts']) == 92
    for row in doc['precincts']:
        assert len(row['seats']) == 2
        row['seats'] = classify(*parsed[row['name']])
    doc['checked_at'] = CHECKED_AT
    doc['method'] = 'election_results'
    doc['as_of'] = '2026-06-10'
    doc['sources'] = [source for source in doc['sources'] if source['url'] not in (URL, INDEX_URL)]
    doc['sources'].append({
        'url': INDEX_URL,
        'title': 'County Clerk election-results index labels the linked two-column 2026 primary report OFFICIAL RESULTS',
        'type': 'source_directory', 'as_of': CHECKED_AT, 'checked_at': CHECKED_AT,
    })
    doc['sources'].append({
        'url': URL,
        'title': 'Cumberland County Clerk official 2026 primary summary report, June 10, 2026; 92 Republican county committee contests',
        'type': 'results', 'as_of': '2026-06-10', 'checked_at': CHECKED_AT, 'sha256': SHA256,
    })
    statuses = [seat['status'] for row in doc['precincts'] for seat in row['seats']]
    doc['totals'] = {'precincts': 92, 'seats': 184, **{
        status: statuses.count(status) for status in ('filled', 'empty', 'empty_no_filer', 'unknown')
    }}
    assert doc['totals'] == {'precincts': 92, 'seats': 184, 'filled': 53,
                             'empty': 67, 'empty_no_filer': 0, 'unknown': 64}
    doc['coverage'] = 'full'
    doc['coverage_note'] = (
        'The county clerk labels its 2026 two-column summary OFFICIAL RESULTS and prints all 92 Republican '
        'county committee contests, each Vote For 2. Named ballot candidates with an unambiguous winning '
        'vote total are filled; seats with no positive write-in votes are empty at the June 10 report date. '
        'Other seats remain unknown pending accepted write-in or later roster evidence.'
    )
    doc['notes'] = (
        'The county clerk official-results page links the two-column report used here. A different by-vote-type '
        'export still says Unofficial Results Report in its own header; it is retained as an inventory source only. '
        'For each contest, a positive-vote named ballot candidate is filled only when the vote total cannot tie '
        'with an omitted write-in for the last of two seats. An unfilled seat with no positive write-in votes is '
        'empty as of June 10, 2026. Any positive write-in leaves remaining occupancy unknown because this '
        'report does not establish acceptance or later appointments. The February 26 county roster predates '
        'the primary and does not establish current membership. Neither election-day status nor this dated '
        'roster proves occupancy on the present check date.'
    )
    TARGET.write_text(json.dumps(doc, indent=2) + '\n')
    print(TARGET, doc['totals'])


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
