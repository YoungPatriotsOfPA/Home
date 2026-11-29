#!/usr/bin/env python3
"""Name Bradford's already-counted 2024 GOP committee ballot winners.

Usage: python3 -I war_map/tools/committee/name-bradford-2024-winners.py RESULTS.pdf [--write]
The April 29, 2024 FINAL county summary is SHA-pinned. Write-in recipients are
left unverified because the report does not establish acceptance or seating.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/bradford.json'
URL = 'https://www.bradfordcountypa.gov/DocumentCenter/View/358/2024-Primary-Results-PDF'
SHA256 = 'ae1620c5ff56375af2565e554b57f37c2b40a55b4225d27bc9ec21c39021d637'
CHECKED = '2026-11-28'
HEADING = re.compile(r'^REPUBLICAN COMMITTEE - (.+)$', re.M)
VOTE_FOR = re.compile(r'^Vote For (\d+)$', re.M)
CANDIDATE = re.compile(r'^(.+?)\s+(\d[\d,]*)\s+\d+(?:\.\d+)?%$', re.M)


def contests(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Bradford official PDF edition has changed; review before updating')
    content = subprocess.check_output(['pdftotext', '-raw', str(pdf), '-'], text=True)
    matches = list(HEADING.finditer(content))
    if len(matches) != 61:
        raise ValueError(f'expected 61 precinct contests; found {len(matches)}')
    parsed = {}
    for index, match in enumerate(matches):
        block = content[match.end():matches[index + 1].start() if index + 1 < len(matches) else None]
        vote_for = VOTE_FOR.search(block)
        if not vote_for:
            raise ValueError(f'{match.group(1)}: missing Vote For allocation')
        ballot = block.split('Write-in', 1)[0]
        candidates = [(name, int(votes.replace(',', ''))) for name, votes in CANDIDATE.findall(ballot)
                      if name != 'No Candidate Filed' and not name.endswith(' (W)')]
        if len({name for name, _ in candidates}) != len(candidates):
            raise ValueError(f'{match.group(1)}: duplicate ballot candidate')
        parsed[match.group(1)] = (int(vote_for.group(1)), candidates)
    if len(parsed) != 61 or sum(allocation for allocation, _ in parsed.values()) != 181:
        raise ValueError('Bradford precinct names or total allocation changed')
    if sum(len(candidates) for _, candidates in parsed.values()) != 43:
        raise ValueError('Bradford named ballot candidate count changed')
    return parsed


def update(document, parsed):
    if document['county'] != 'Bradford' or document['as_of'] != '2024-04-29':
        raise ValueError('Bradford county base evidence changed')
    if document['totals'] != {'precincts': 61, 'seats': 181, 'filled': 43,
                              'empty': 15, 'empty_no_filer': 0, 'unknown': 123}:
        raise ValueError('Bradford seat totals changed')
    source = next((s for s in document['sources'] if s['url'] == URL), None)
    if source is None or source['type'] != 'results':
        raise ValueError('official results source missing')
    source['sha256'] = SHA256
    if {p['name'] for p in document['precincts']} != set(parsed):
        raise ValueError('Bradford precinct roster changed')
    named = 0
    for precinct in document['precincts']:
        allocation, candidates = parsed[precinct['name']]
        if allocation != len(precinct['seats']):
            raise ValueError(f"{precinct['name']}: allocation differs from official result")
        filled = [seat for seat in precinct['seats'] if seat['status'] == 'filled']
        if len(filled) != len(candidates):
            raise ValueError(f"{precinct['name']}: filled count differs from ballot result")
        for seat, (name, votes) in zip(filled, candidates):
            if votes <= 0 or seat.get('holder') not in (None, name):
                raise ValueError(f"{precinct['name']}: conflicting or zero-vote holder")
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
            named += 1
    if named != 43:
        raise ValueError(f'expected 43 named winners; found {named}')
    document['checked_at'] = CHECKED
    note = (' All 43 filled ballot-winner seats are named from the SHA-pinned April 29, '
            '2024 FINAL county summary. That election result does not verify present-day occupancy.')
    if note not in document['notes']:
        document['notes'] += note
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    document = update(json.loads(COUNTY.read_text()), contests(args.results))
    if args.write:
        COUNTY.write_text(json.dumps(document, indent=2, ensure_ascii=False) + '\n')
    print('Bradford: 61 contests, 181 seats, 43 named ballot winners verified')


if __name__ == '__main__':
    main()
