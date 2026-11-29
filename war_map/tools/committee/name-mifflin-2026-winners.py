#!/usr/bin/env python3
"""Name already-counted Mifflin GOP precinct winners from the official 2026 PDF.

Usage: python3 -I war_map/tools/committee/name-mifflin-2026-winners.py RESULTS.pdf [--write]
The PDF is pinned to the county's June 4, 2026 official summary edition.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/mifflin.json'
URL = 'https://www.mifflincountypa.gov/getmedia/1c448b72-97ad-43ff-8e51-973cc96ef3bf/2026-Primary-Election-Official-Results'
SHA256 = '50f47e73f24c6b400573f2c485e4e3447b6a25807f77e1ebe61bee2aaa41a230'
CHECKED = '2026-11-28'
PREFIX = 'REP REPRESENTATIVE OF THE REPUBLICAN PRECINCT COMMITTEE '
HEADING = re.compile(r'^' + re.escape(PREFIX) + r'(.+)$', re.M)
VOTE_FOR = re.compile(r'^Vote For (\d+)$', re.M)
CANDIDATE = re.compile(r'^([A-Z][A-Z .\-\']+?)\s{2,}(\d+)\s', re.M)


def contests(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Mifflin official PDF edition has changed; review it before updating')
    content = subprocess.check_output(['pdftotext', '-layout', str(pdf), '-'], text=True)
    matches = list(HEADING.finditer(content))
    if len(matches) != 26:
        raise ValueError(f'expected 26 precinct contests; found {len(matches)}')
    parsed = {}
    for index, match in enumerate(matches):
        block = content[match.end():matches[index + 1].start() if index + 1 < len(matches) else None]
        # Exclude all other report material after the last committee contest.
        block = block.split('Election Summary - 06/04/2026', 1)[0]
        vote_for = VOTE_FOR.search(block)
        if not vote_for:
            raise ValueError(f'{match.group(1)}: missing Vote For allocation')
        ballot = block.split('Write-In Totals', 1)[0]
        choices = [(int(votes), name.title()) for name, votes in CANDIDATE.findall(ballot)]
        if len({name for _, name in choices}) != len(choices):
            raise ValueError(f'{match.group(1)}: duplicate candidate')
        parsed[match.group(1)] = (int(vote_for.group(1)), choices)
    if len(parsed) != 26 or sum(count for count, _ in parsed.values()) != 109:
        raise ValueError('Mifflin precinct names or total allocation changed')
    return parsed


def update(document, parsed):
    if document['county'] != 'Mifflin' or document['as_of'] != '2026-06-04':
        raise ValueError('Mifflin county base evidence changed')
    if document['totals'] != {'precincts': 26, 'seats': 109, 'filled': 36,
                              'empty': 3, 'empty_no_filer': 0, 'unknown': 70}:
        raise ValueError('Mifflin seat totals changed')
    source = next((s for s in document['sources'] if s['url'] == URL), None)
    if source is None or source['type'] != 'results':
        raise ValueError('official results source missing')
    source['sha256'] = SHA256
    if {p['name'] for p in document['precincts']} != set(parsed):
        raise ValueError('Mifflin precinct roster changed')
    named = 0
    for precinct in document['precincts']:
        allocation, candidates = parsed[precinct['name']]
        if allocation != len(precinct['seats']):
            raise ValueError(f"{precinct['name']}: allocation differs from official result")
        filled = [seat for seat in precinct['seats'] if seat['status'] == 'filled']
        ranked = sorted(candidates, reverse=True)
        if len(filled) > len(ranked) or (len(ranked) > len(filled) and ranked[len(filled)][0] == ranked[len(filled) - 1][0]):
            raise ValueError(f"{precinct['name']}: filled count conflicts with candidate result")
        for seat, (_, name) in zip(filled, ranked):
            if seat.get('holder') not in (None, name):
                raise ValueError(f"{precinct['name']}: conflicting holder")
            seat.update(holder=name, source_url=URL, source_checked_at=CHECKED)
            named += 1
    if named != 36:
        raise ValueError(f'expected 36 named winners; found {named}')
    document['checked_at'] = CHECKED
    note = (' The 36 filled ballot-winner seats are named from the pinned June 4, 2026 '
            'official summary; this election result does not verify present-day occupancy.')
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
    print('Mifflin: 26 contests, 109 seats, 36 named ballot winners verified')


if __name__ == '__main__':
    main()
