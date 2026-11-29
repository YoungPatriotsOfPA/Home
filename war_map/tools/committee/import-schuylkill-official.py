#!/usr/bin/env python3
"""Reconcile Schuylkill's official 2026 committee results with its seat list.

Download the PDF linked as the 2026 Primary Official Final Results Election
Summary on the county election-results page. Run with the saved PDF; omit
--write to inspect totals and add --write after review. The SHA-256 guard pins
this importer to the June 8, 2026 official report; update the guard only after
checking a replacement county report.
"""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/schuylkill.json'
SOURCE_URL = ('https://www.schuylkillcountypa.gov/Document_Center/Departments/'
              'Election%20Bureau/2026/Primary/Election%20Results/'
              '2026%20Primary%20Official%20Final%20Results.pdf')
SOURCE_SHA256 = '659d00515980888e53fcb6517833fbcb27e52a40cd15cc1458269825c866e74a'
CONTEST = re.compile(r'^\s*Rep MEMBER OF REPUBLICAN COUNTY COMMITTEE ([^\n]+)\nVote For 1', re.M)
ROW = re.compile(r'^\s*([A-Za-z][^\n]*?)\s+([1-9]\d*)\s*$', re.M)
NON_CANDIDATE = ('Write-In:', 'Write-In Totals', 'Not Assigned', 'Total Votes Cast',
                 'Overvotes', 'Undervotes', 'Contest Totals', 'Precincts Reporting',
                 'Final Results', 'Report generated', 'Page ', 'Vote For', 'TOTAL',
                 'Summary Results', 'Primary Election', 'May 19th', 'Schuylkill County')


def result_rows(pdf):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f'Unexpected county PDF SHA-256: {digest}')
    text = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], check=True,
                          capture_output=True, text=True).stdout
    if 'OFFICIAL RESULTS' not in text or 'Final Results - 06/08/2026' not in text:
        raise ValueError('County report is not the June 8 official final report')
    matches = list(CONTEST.finditer(text))
    if len(matches) != 125:
        raise ValueError(f'Expected 125 Republican county committee contests, found {len(matches)}')
    results = {}
    for match in matches:
        name = match.group(1).strip()
        chunk = text[match.end():].split('Precincts Reporting', 1)[0]
        if 'Write-In Totals' not in chunk or 'Total Votes Cast' not in chunk:
            raise ValueError(f'Incomplete official contest: {name}')
        candidate_area = chunk.split('Write-In Totals', 1)[0]
        candidates = [(candidate.strip(), int(votes)) for candidate, votes in ROW.findall(candidate_area)
                      if not candidate.strip().startswith(NON_CANDIDATE)]
        write_ins = re.search(r'Write-In Totals\s+(\d+)', chunk)
        total = re.search(r'Total Votes Cast\s+(\d+)', chunk)
        if not write_ins or not total or len(candidates) > 1:
            raise ValueError(f'Ambiguous official contest: {name}')
        write_ins, total = int(write_ins.group(1)), int(total.group(1))
        if sum(votes for _, votes in candidates) + write_ins != total:
            raise ValueError(f'Votes do not balance: {name}')
        if candidates:
            status, holder = 'filled', candidates[0][0]
        elif write_ins:
            status, holder = 'unknown', None
        elif total == 0:
            status, holder = 'empty', None
        else:
            raise ValueError(f'Unexpected result: {name}')
        if name in results:
            raise ValueError(f'Duplicate contest: {name}')
        results[name] = status, holder
    if Counter(status for status, _ in results.values()) != {'filled': 37, 'unknown': 83, 'empty': 5}:
        raise ValueError('Official status totals changed; inspect the new report')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    results = result_rows(args.pdf)
    county = json.loads(COUNTY.read_text())
    precincts = county['precincts']
    if len(precincts) != 125 or {p['name'] for p in precincts} != set(results):
        raise ValueError('Official precinct labels do not match the existing 125-seat inventory')
    for precinct in precincts:
        if len(precinct['seats']) != 1:
            raise ValueError(f'Expected one position: {precinct["name"]}')
        status, holder = results[precinct['name']]
        precinct['seats'] = [{'seat': 'Member', 'status': status,
                              **({'holder': holder} if holder else {})}]
    county['method'] = 'election_results'
    county['as_of'] = '2026-06-08'
    county['checked_at'] = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    county['sources'] = [source for source in county['sources']
                         if source['url'] != SOURCE_URL and 'unofficial' not in source['title'].lower()]
    county['sources'].append({
        'url': SOURCE_URL,
        'title': 'Schuylkill County Election Bureau 2026 Primary Official Final Results, election summary, generated June 8, 2026',
        'type': 'results', 'as_of': '2026-06-08', 'sha256': SOURCE_SHA256,
    })
    county['totals'].update({'filled': 37, 'empty': 5, 'empty_no_filer': 0, 'unknown': 83})
    county['notes'] = (
        'The official final June 8, 2026 county report contains one Vote For 1 Republican county '
        'committee contest in each of 125 precincts. Thirty-seven named ballot candidates received '
        'votes and are recorded as filled at the source date; five contests have no candidate and zero '
        'votes and are recorded as empty at the source date. The other 83 contests have write-in votes '
        'without a separately certified accepted winner, so occupancy remains unknown. Even named '
        'write-in vote recipients are not assumed to have qualified or accepted. Later appointments '
        'are not reflected. The party rule behind the single seat per precinct was not located.'
    )
    print(json.dumps(county['totals'], indent=2))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=2) + '\n')


if __name__ == '__main__':
    main()
