#!/usr/bin/env python3
"""Verify Sharon and Barkhamsted's pinned 2026 RTC allocation notices.

Run with --sharon <notice.pdf> --barkhamsted <notice.doc>. A revised notice or
later selection cycle needs a source review and new hashes before data changes.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ct/committee/northwest-hills-planning-region.json'
SOURCES = {
    'Sharon': (
        'https://www.sharonct.gov/AgendaCenter/ViewFile/Agenda/_01162026-845',
        '9697e4624547f08bf25a607a7b22205ecfb853353ed4beef46a6b0086edeca46',
        20, 8,
    ),
    'Barkhamsted': (
        'https://municipal-documents.s3.amazonaws.com/uploads/barkhamsted-ct/town-clerk/documents/notices/146607/Legal%20notice%20Rep%20Comm%20members.doc',
        'dbe3191caeddb59d1edf50124783d20f8ab4ad96690692cf3de3511e0b6a126e',
        35, 24,
    ),
}


def extract(path, kind):
    command = (['pdftotext', '-layout', str(path), '-'] if kind == 'pdf'
               else ['textutil', '-convert', 'txt', '-stdout', str(path)])
    return subprocess.check_output(command, text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sharon', type=Path, required=True)
    parser.add_argument('--barkhamsted', type=Path, required=True)
    args = parser.parse_args()
    county = json.loads(COUNTY.read_text())
    if county['county'] != 'Northwest Hills Planning Region':
        raise ValueError('Unexpected CT region file')
    for town, path, kind in [('Sharon', args.sharon, 'pdf'),
                             ('Barkhamsted', args.barkhamsted, 'doc')]:
        url, expected_hash, capacity, endorsed = SOURCES[town]
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
            raise ValueError(f'{town}: notice edition changed')
        text = ' '.join(extract(path, kind).split())
        if town == 'Sharon':
            expected = f'A certified list of {endorsed} Republican party-endorsed candidates'
            allocation = 'The number of Town Committee Members to be elected, under party rules, is 20.'
            section = text.split(expected, 1)[1]
        else:
            expected = f'A certified list of {endorsed} Republican party-endorsed candidates'
            allocation = 'The number of Town Committee Members to be elected under party rules is 35.'
            section = text.split(expected, 1)[1]
        if allocation not in section:
            raise ValueError(f'{town}: seat allocation changed')
        source = next((s for s in county['sources'] if s['url'] == url), None)
        unit = next((p for p in county['precincts']
                     if p['name'] == f'{town} Republican Town Committee at-large'), None)
        if not source or source.get('sha256') != expected_hash or not unit:
            raise ValueError(f'{town}: source or unit missing')
        if len(unit['seats']) != capacity or any(s['status'] != 'unknown' for s in unit['seats']):
            raise ValueError(f'{town}: seat capacity or status changed')
        print(f'{town}: {capacity} authorized RTC positions, occupancy unknown')


if __name__ == '__main__':
    main()
