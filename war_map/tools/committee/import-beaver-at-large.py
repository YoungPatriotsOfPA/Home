#!/usr/bin/env python3
"""Include Beaver County's 2024 Republican municipal at-large committee contests.

Run with the county's official April 2024 Summary Results Report PDF and the
certified 2026 primary PDF. The 2026 report has no Republican county committee
contest. This script
adds election-evidenced positions only; undifferentiated write-in totals do not
certify an individual winner or establish a current vacancy.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'committee/beaver.json'
REPORT_URL = ('https://www.beavercountypa.gov/getmedia/'
              '2145b2e1-e2ae-4e76-a59e-7d5ceb30769d/April-2024-Summary-Report.pdf')
REPORT_SHA = 'b684cc25b1728e4f5355f307e39fb78325f14e07c6aebcf1f1a860fc37817dbe'
CERT_URL = ('https://beavercountypa.gov/getmedia/e72824a5-d3a3-4ef7-ab27-43b3e8106f5c/'
            '2026-General-Primary-Beaver-County-Precinct-Report-Upload6_Certified.pdf')
CERT_SHA = '6c6424da281de2bc12521ac6a158dbe9e5107d328320cd96c31c9a167d0ddc6e'
HEADING = re.compile(r'^ REP REPUBLICAN COMMITTEE MEMBER AT-LARGE (.+)$', re.M)
CANDIDATE = re.compile(r"^([A-Z][A-Z .'-]+?)\s+(\d+)\s+\d+\s+\d+\s+\d+\s*$", re.M)
OLD_NOTE = ("Separately, the 2024 ballot also had 20 municipal 'Committee Member At-Large' "
            "contests electing 69 at-large seats, which are not precinct seats and are "
            "excluded from these totals (their status by the same rules: filled 5, unknown 64).")
NEW_NOTE = ("The 2024 ballot also had 20 separate municipal 'Committee Member At-Large' "
            "contests electing 69 additional at-large positions; these are listed separately "
            "from precinct seats (5 named ballot winners, 64 unknown where write-in votes were "
            "cast). At-large positions have no single precinct map match.")


def main(path, certified_path):
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == REPORT_SHA, 'Official report edition changed; review before updating'
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    assert 'OFFICIAL RESULTS' in text and 'INCLUDING WRITE-IN VOTES' in text
    assert hashlib.sha256(certified_path.read_bytes()).hexdigest() == CERT_SHA, '2026 certified report changed; review before updating'
    certified_text = subprocess.check_output(['pdftotext', '-layout', str(certified_path), '-'], text=True)
    assert 'DEMOCRATIC COMMITTEEMAN' in certified_text
    assert not re.search(r'REPUBLICAN COMMITTEE(?:MAN|WOMAN| MEMBER AT-LARGE)', certified_text), '2026 Republican contest found; review its results'
    matches = list(HEADING.finditer(text))
    assert len(matches) == 20, f'Expected 20 at-large contests; found {len(matches)}'
    first_precinct = text.find('REP REPUBLICAN COMMITTEEMAN', matches[-1].end())
    assert first_precinct > matches[-1].end()
    at_large = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else first_precinct
        block = text[match.end():end]
        vote_for = re.findall(r'^Vote For (\d+)\s*$', block, re.M)
        write_ins = re.findall(r'^Write-In Totals\s+(\d+)', block, re.M)
        assert len(vote_for) == len(write_ins) == 1
        count, write_in_total = int(vote_for[0]), int(write_ins[0])
        named = [(name.strip(), int(votes)) for name, votes in CANDIDATE.findall(block.split('Write-In Totals')[0])]
        assert count >= len(named)
        assert all(votes > write_in_total for _, votes in named), (match.group(1), named, write_in_total)
        seats = [
            {'seat': f'At-Large Member {j}', 'status': 'filled', 'holder': name,
             'source_url': REPORT_URL, 'source_checked_at': '2026-11-28'}
            for j, (name, _) in enumerate(named, 1)
        ]
        seats.extend({'seat': f'At-Large Member {j}', 'status': 'unknown'}
                     for j in range(len(named) + 1, count + 1))
        at_large.append({'name': f'At-Large — {match.group(1).title()}', 'unit_type': 'at_large',
                         'source_url': REPORT_URL, 'seats': seats})
    assert sum(len(p['seats']) for p in at_large) == 69
    assert sum(s['status'] == 'filled' for p in at_large for s in p['seats']) == 5
    assert len({p['name'] for p in at_large}) == 20
    doc = json.loads(TARGET.read_text())
    assert any(s['url'] == REPORT_URL and s.get('sha256') == REPORT_SHA for s in doc['sources'])
    certified_sources = [s for s in doc['sources'] if s['url'] == CERT_URL]
    assert len(certified_sources) == 1
    certified_sources[0]['sha256'] = CERT_SHA
    current = [p for p in doc['precincts'] if p['name'].startswith('At-Large — ')]
    if current:
        legacy = [{k: v for k, v in p.items() if k != 'unit_type'} for p in at_large]
        assert current == at_large or current == legacy, 'Existing at-large positions differ from the pinned report'
        for p in current:
            p['unit_type'] = 'at_large'
    else:
        assert len(doc['precincts']) == 129 and doc['totals']['seats'] == 258
        doc['precincts'].extend(at_large)
    assert OLD_NOTE in doc['notes'] or NEW_NOTE in doc['notes']
    doc['notes'] = doc['notes'].replace(OLD_NOTE, NEW_NOTE)
    # The county now has variable-size at-large contests alongside two-seat precincts.
    doc.pop('seats_per_precinct', None)
    doc['checked_at'] = '2026-11-28'
    doc['totals'] = {
        'precincts': sum(p.get('unit_type') != 'at_large' for p in doc['precincts']),
        'seats': sum(len(p['seats']) for p in doc['precincts']),
        **{status: sum(s['status'] == status for p in doc['precincts'] for s in p['seats'])
           for status in ('filled', 'empty', 'empty_no_filer', 'unknown')},
    }
    assert doc['totals'] == {'precincts': 129, 'seats': 327, 'filled': 22,
                             'empty': 27, 'empty_no_filer': 0, 'unknown': 278}
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Beaver County: 20 at-large contests, 69 positions; 5 filled, 64 unknown')


if __name__ == '__main__':
    assert len(sys.argv) == 3, 'Usage: import-beaver-at-large.py <official-2024-report.pdf> <certified-2026-report.pdf>'
    main(Path(sys.argv[1]), Path(sys.argv[2]))
