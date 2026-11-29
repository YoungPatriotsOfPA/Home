#!/usr/bin/env python3
"""Verify Forest PA's nine 2026 Republican committee sample ballots.

Download the county-hosted primary sample ballot PDF and pass its path here.
Use --ocr to repeat the ballot-text check; --write sets the nine two-seat
allocations. Ballot space does not establish a current winner or vacancy.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/forest.json'
URL = 'https://www.co.forest.pa.us/Sample%20Ballots%202026%20Primary.pdf?t=202605011432000'
SHA256 = 'e2944eaf56ac28f10d15098a556b8862939f116f95aaa60af329a99a998bb15b'
PRECINCTS = (
    'BARNETT TOWNSHIP', 'GREEN TOWNSHIP', 'HARMONY TOWNSHIP',
    'HICKORY TOWNSHIP', 'HOWE TOWNSHIP', 'JENKS TOWNSHIP',
    'KINGSLEY TOWNSHIP', 'TIONESTA BOROUGH', 'TIONESTA TOWNSHIP',
)


def check_pdf(pdf, deep):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != SHA256:
        raise ValueError(f'Forest County sample ballot PDF changed: {digest}')
    info = subprocess.run(['pdfinfo', str(pdf)], capture_output=True,
                          text=True, check=True).stdout
    if not re.search(r'^Pages:\s+18\s*$', info, re.M):
        raise ValueError('Expected nine Democratic and nine Republican ballot pages')
    if not deep:
        return
    with tempfile.TemporaryDirectory(prefix='forest-pa-ballots-') as directory:
        prefix = str(Path(directory) / 'page')
        subprocess.run(['pdftoppm', '-f', '10', '-l', '18', '-r', '120',
                        '-gray', '-png', str(pdf), prefix], check=True,
                       capture_output=True)
        images = sorted(Path(directory).glob('page-*.png'))
        if len(images) != 9:
            raise ValueError('Expected nine Republican ballot page images')
        for index, image in enumerate(images):
            text = subprocess.run(['tesseract', str(image), 'stdout'], check=True,
                                  capture_output=True, text=True).stdout.upper()
            marker = 'REPUBLICAN COMMITTEE MEMBER'
            if marker not in text:
                raise ValueError(f'Missing committee contest on Republican ballot {index + 1}')
            # The ballot is scanned; OCR interleaves neighboring columns and
            # mangles some letters, but the two-seat word remains legible.
            if 'TWO' not in text[text.index(marker):text.index(marker) + 180]:
                raise ValueError(f'Missing two-seat vote limit on Republican ballot {index + 1}')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sample_ballots_pdf', type=Path)
    ap.add_argument('--ocr', action='store_true', help='OCR all nine Republican ballot pages')
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()
    check_pdf(args.sample_ballots_pdf, args.ocr)
    county = json.loads(COUNTY.read_text())
    names = tuple(row['name'] for row in county['precincts'])
    if set(names) != set(PRECINCTS) or len(names) != 9:
        raise ValueError('Forest county precinct names differ from the nine ballot pages')
    rows = [{**{k: v for k, v in row.items() if k != 'seats'},
             'seats': [{'seat': 'Male member', 'status': 'unknown'},
                       {'seat': 'Female member', 'status': 'unknown'}]}
            for row in county['precincts']]
    if not args.write:
        if county['precincts'] != rows:
            raise ValueError('Forest stored seat list differs from 2026 sample ballots')
        print('Forest verified: nine precincts, 18 allocated seats, occupancy unknown')
        return
    county.update({
        'method': 'seat_allocation',
        'election': 'May 19, 2026 General Primary; Republican committee member contest',
        'as_of': '2026-05-19',
        'checked_at': '2026-11-28',
        'seats_per_precinct': 2,
        'precincts': rows,
        'totals': {'precincts': 9, 'seats': 18, 'filled': 0, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': 18},
        'notes': ('The Forest County Election Office 2026 Republican primary sample ballot PDF '
                  'has nine precinct-specific Republican pages. Each displays a Republican '
                  'Committee Member contest for one male and one female, Vote For Not More '
                  'Than Two. This verifies 18 authorized election positions for the May 19, '
                  '2026 primary, consistent with the historical 2022 results. The sample '
                  'ballots do not certify winners or later appointments. All 18 occupancy '
                  'statuses remain unknown; no vacancy is inferred from blank candidate lines.'),
    })
    county['sources'] = [s for s in county['sources'] if s['url'] not in
                         (URL, 'https://www.co.forest.pa.us/departments/specimen_ballots.php')]
    county['sources'].append({
        'url': URL,
        'title': 'Forest County Board of Elections official May 19, 2026 Republican primary sample ballots: one male and one female committee member, vote for not more than two in each of nine precincts',
        'type': 'rules', 'as_of': '2026-05-19', 'sha256': SHA256,
    })
    county['sources'].append({
        'url': 'https://www.co.forest.pa.us/departments/specimen_ballots.php',
        'title': 'Forest County Election Office specimen-ballot directory linking the 2026 primary PDF',
        'type': 'source_directory', 'as_of': '2026-11-28',
    })
    COUNTY.write_text(json.dumps(county, indent=2) + '\n')
    print('Wrote Forest: nine precincts, 18 unknown-occupancy seats')


if __name__ == '__main__':
    main()
