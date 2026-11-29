#!/usr/bin/env python3
"""Verify Somerville's 2024 Republican Ward 1 committee winners.

Download the city archive's official March 5, 2024 results PDF and pass its
path. Use --write after review to update Middlesex County. This establishes
election outcomes, not current committee membership.
"""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ma/committee/middlesex-county.json'
URL = 'https://electionarchive.somervillema.gov/eng/files/serve/114'
SHA256 = 'da965967fd2b056090d83176b340d954f913687e79595951b4a7321b3db5ba85'
WINNERS = [('CHRISTINE H. DOHERTY', 153), ('BRIAN J. ANALETTO', 119),
           ('JAMES L. DOLAN', 112), ('MARJORIE BETH SPENCER', 98)]


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Somerville PDF SHA-256 changed; review the source again')
    content = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    block = content.split('WARD COMMITTEE WARD 1\n', 1)[1].split('WARD COMMITTEE WARD 2\n', 1)[0]
    for name, votes in WINNERS:
        pattern = rf'(?m)^{re.escape(name)}\s+(?:\d+\s+){{5}}{votes}\s+'
        if not re.search(pattern, block):
            raise ValueError(f'Ward 1 result changed: {name}')
    if not re.search(r'(?m)^WRITE IN\s+(?:\d+\s+){5}17\s+', block):
        raise ValueError('Ward 1 aggregate write-in total changed')
    if len(WINNERS) > 7 or min(v for _, v in WINNERS) <= 17:
        raise ValueError('Named winners may not outrank all write-ins')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.pdf)
    county = json.loads(COUNTY.read_text())
    ward = next(p for p in county['precincts'] if p['name'] == 'Somerville Ward 1')
    if len(ward['seats']) != 7:
        raise ValueError('Somerville Ward 1 allocation changed')
    for i, seat in enumerate(ward['seats']):
        if seat['status'] != 'unknown' and not (
            i < len(WINNERS) and seat['status'] == 'filled' and
            seat.get('holder') == WINNERS[i][0] and seat.get('source_url') == URL
        ):
            raise ValueError('Ward 1 has later evidence; reconcile manually')
    for i, (name, _) in enumerate(WINNERS):
        ward['seats'][i].update(status='filled', holder=name, source_url=URL,
                                source_checked_at='2026-11-28')
    county['sources'] = [s for s in county['sources'] if s['url'] != URL]
    county['sources'].append({
        'url': URL,
        'title': 'City of Somerville March 5, 2024 official election totals, Republican Ward 1 committee (page 10): four named candidates outrank all write-ins',
        'type': 'results', 'as_of': '2024-03-05', 'sha256': SHA256,
    })
    county['checked_at'] = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    county['totals']['filled'] = sum(s['status'] == 'filled' for p in county['precincts'] for s in p['seats'])
    county['totals']['unknown'] = sum(s['status'] == 'unknown' for p in county['precincts'] for s in p['seats'])
    marker = ' Somerville official result check: '
    county['notes'] = county['notes'].split(marker)[0] + marker + (
        'The city-published March 5, 2024 election totals name four Republican'
        ' Ward 1 candidates, each with more votes than all 17 unidentified'
        ' write-ins combined, for seven authorized seats. All four won'
        ' election-date seats; the other three and later membership changes remain unknown.')
    print(json.dumps({'somerville_named_winners': len(WINNERS),
                      'middlesex_filled': county['totals']['filled'],
                      'middlesex_unknown': county['totals']['unknown']}))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
