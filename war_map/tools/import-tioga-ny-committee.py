#!/usr/bin/env python3
"""Import Tioga, NY's dated minimum GOP county-committee district inventory.

Download the two official PDFs linked in SOURCES and run:

  python3 -I war_map/tools/import-tioga-ny-committee.py FILINGS.pdf PROFILE.pdf
  python3 -I war_map/tools/import-tioga-ny-committee.py FILINGS.pdf PROFILE.pdf --write

The county's 2026 profile lists all 34 election districts. New York Election
Law §2-104 requires at least two county committee positions in each. The
filing report confirms vote-for-two in 16 districts but does not establish
elected winners. Additional party-defined positions, current occupants, and
vacancies remain unverified. This is a partial lower bound.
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


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'states/ny/committee/tioga-county.json'
FILINGS_URL = 'https://www.tiogacountyny.gov/media/irlcw4ke/who-filed-as-of-4-7-2026_party-positions.pdf'
FILINGS_SHA256 = '51b1608bc114f73fc49c9592e2bac729c3193a29af750e2f5d8ed45e8e393b0f'
PROFILE_URL = 'https://www.tiogacountyny.gov/media/ci1peruv/2026-tioga-county-political-subdivision-profile.pdf'
PROFILE_SHA256 = '6a45762c62d1ca6058b6d69f17bb6d512674304d92f00b95213e5946ae3f42b3'
RESULTS_URL = 'https://www.tiogacountyny.gov/media/liqdvy3k/official-results_pe26_amended-7-9-26.pdf'
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
TOWNS = ('BARTON', 'BERKSHIRE', 'CANDOR', 'NEWARK VALLEY', 'NICHOLS',
         'OWEGO', 'RICHFORD', 'SPENCER', 'TIOGA')
DISTRICT_COUNTS = {'Barton': 6, 'Berkshire': 1, 'Candor': 3,
                   'Newark Valley': 2, 'Nichols': 2, 'Owego': 15,
                   'Richford': 1, 'Spencer': 2, 'Tioga': 2}


def pdf_text(path, expected_hash):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected_hash:
        raise ValueError(f'{path}: unexpected SHA-256 {actual}')
    return subprocess.run(['pdftotext', '-layout', str(path), '-'],
                          check=True, text=True, capture_output=True).stdout


def filing_units(text):
    if 'Disposition: VALID' not in text or 'Only Committee Offices' not in text:
        raise ValueError('Filing report selection criteria changed')
    parts = re.split(r'Office Type: COUNTY COMMITTEE\s+Vote For: (\d+)', text)
    units = Counter()
    for i in range(1, len(parts) - 1, 2):
        vote_for = int(parts[i])
        section = parts[i + 1].split('Office Type:')[0]
        match = re.search(r'\bREP\s+(.+?)/000/(\d{3})-CC\b', section)
        if not match:
            continue
        if vote_for != 2:
            raise ValueError(f'Unexpected GOP capacity: {match.groups()} {vote_for}')
        units[(match.group(1).strip(), int(match.group(2)))] += 1
    if len(units) != 16 or sum(units.values()) != 27 or max(units.values()) > 2:
        raise ValueError(f'Unexpected valid GOP filings: {len(units)} units, {sum(units.values())} filers')
    return units


def profile_units(text):
    section = text.split('COUNTY LEGISLATIVE DISTRICTS', 1)[1].split('TOWNS', 1)[0]
    groups = re.findall(r'\b(' + '|'.join(TOWNS) + r')\s+(\d+(?:,\s*\d+)*)', section)
    if len(groups) != 14:
        raise ValueError(f'Expected 14 county profile district groups; got {len(groups)}')
    units = set()
    for town, numbers in groups:
        for number in numbers.split(','):
            unit = (town.title(), int(number.strip()))
            if unit in units:
                raise ValueError(f'Duplicate profile district {unit}')
            units.add(unit)
    counts = Counter(town for town, _ in units)
    if len(units) != 34 or counts != DISTRICT_COUNTS:
        raise ValueError(f'County profile election districts changed: {counts}')
    return units


def build(filings_pdf, profile_pdf):
    filings = pdf_text(filings_pdf, FILINGS_SHA256)
    profile = pdf_text(profile_pdf, PROFILE_SHA256)
    if 'TIOGA COUNTY POLITICAL SUBDIVISION PROFILE 2026' not in profile or \
            not re.search(r'Total Election Districts\s+34\b', profile):
        raise ValueError('Expected 2026 profile with 34 election districts')
    filed = filing_units(filings)
    units = profile_units(profile)
    if not set(filed).issubset(units):
        raise ValueError('Valid Republican filing district absent from the county profile')
    checked_at = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    precincts = [
        {'name': f'{town} District {district}', 'seats': [
            {'seat': 'Member 1', 'status': 'unknown'},
            {'seat': 'Member 2', 'status': 'unknown'}]}
        for town, district in sorted(units)
    ]
    return {
        'county': 'Tioga County', 'checked_at': checked_at,
        'method': 'seat_allocation',
        'election': 'June 23, 2026 Republican Primary; current party allocation and winners unverified',
        'as_of': '2026-01-02', 'seats_per_precinct': 2,
        'sources': [
            {'url': FILINGS_URL, 'title': 'Tioga County BOE valid committee-position filings as of April 7, 2026; 16 Republican election districts, 27 filers, vote for two in each',
             'type': 'candidate_listing', 'as_of': '2026-04-07', 'sha256': FILINGS_SHA256},
            {'url': PROFILE_URL, 'title': 'Tioga County BOE 2026 political subdivision profile; all 34 current election districts',
             'type': 'seat_allocation', 'as_of': '2026-01-02', 'sha256': PROFILE_SHA256},
            {'url': LAW_URL, 'title': 'New York Election Law §2-104: at least two county committee members per election district',
             'type': 'rules', 'as_of': checked_at},
            {'url': RESULTS_URL, 'title': 'Tioga County BOE amended official 2026 primary results; no county committee contest appears in this report',
             'type': 'results', 'as_of': '2026-07-09'},
        ],
        'precincts': precincts,
        'totals': {'precincts': 34, 'seats': 68, 'filled': 0,
                   'empty': 0, 'empty_no_filer': 0, 'unknown': 68},
        'coverage': 'partial',
        'coverage_note': 'The 2026 county profile lists 34 election districts and state law requires at least two county committee members from each: 68 minimum positions. The valid-filing report confirms vote-for-two in 16 districts. Additional party-defined seats, winners, current membership and vacancies are unverified.',
        'notes': 'Twenty-seven valid Republican committee candidates filed in 16 of the 34 current election districts. Candidate filings establish neither election winners nor current membership. New York Election Law §2-104 provides a two-member minimum in every election district; the remaining 18 district labels come from the county\'s 2026 profile. The official 2026 primary results PDF omits these uncontested committee contests; no-filer and vacancy status is not inferred. This partial minimum is excluded from statewide totals.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('filings_pdf', type=Path)
    parser.add_argument('profile_pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc = build(args.filings_pdf, args.profile_pdf)
    print(json.dumps(doc['totals'], indent=2))
    if args.write:
        existing = json.loads(OUTPUT.read_text())
        if existing['coverage'] != 'partial' or any(
            seat['status'] != 'unknown'
            for precinct in existing['precincts'] for seat in precinct['seats']
        ):
            raise ValueError('Existing Tioga results need manual reconciliation')
        OUTPUT.write_text(json.dumps(doc, indent=2) + '\n')
    elif json.loads(OUTPUT.read_text()) != doc:
        raise ValueError('Stored Tioga minimum differs; review and rerun with --write')


if __name__ == '__main__':
    main()
