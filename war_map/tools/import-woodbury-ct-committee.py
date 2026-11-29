#!/usr/bin/env python3
"""Add Woodbury's posted RTC allocation and explicitly listed voting members.

Save the party's current Who's Who HTML and 2026 bylaws PDF, then run:
  python3 -I war_map/tools/import-woodbury-ct-committee.py ROSTER.html BYLAWS.pdf
Add --write only after reviewing a changed source. Officers are recorded
separately because the bylaws do not require officers to hold voting seats.
"""

import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/ct/committee/naugatuck-valley-planning-region.json'
ROSTER_URL = 'https://woodburyrtc.org/wrtc-whos-who/'
BYLAWS_URL = 'https://woodburyrtc.org/wp-content/uploads/2026/10/WRTC-Bylaws_effective-2026-02-25.pdf'
REGION_URL = 'https://portal.ct.gov/-/media/opm/igpp/municipal-directories/municipalities-planning-region-cog.pdf'
ROSTER_SHA = 'b63740aec9534aa81a3a7791462ca2caf4d7ac0a811a8a5477f2bb60d4404bae'
BYLAWS_SHA = '9822c99e4aa9cca3c63b68d73ba19b50f5d343258bd048b2e4f54b4e6b9a3260'
CHECKED = '2026-11-28'
MEMBERS = [
    'Dennis Roberts', 'John Hughes', 'Bob DeLuca', 'Robert Scott',
    'Lee Warner', 'Drew Gwiazdoski', 'George P. Romano',
    'Thomas Amatruda', 'Charmaigne Samoska', 'Vania Herman',
]
OFFICERS = [
    ('Chair', 'Paul Luchetti'), ('Vice Chair', 'Stanton Love'),
    ('Secretary', 'Nancy Mackey'), ('Treasurer', 'Burt Stevens'),
]


def checked(path, digest):
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != digest:
        raise ValueError(f'{path}: source hash changed: {actual}')
    return raw


def roster_rows(raw):
    pairs = re.findall(
        r'<h2 class="team-member--name">(.*?)</h2><div class="team-member--position"[^>]*>(.*?)</div>',
        raw.decode('utf-8'), re.S)
    clean = lambda s: html.unescape(re.sub('<[^>]+>', '', s)).strip()
    return [(clean(name), ' '.join(clean(role).split())) for name, role in pairs]


def expected_record(original):
    doc = dict(original)
    doc['method'] = 'roster'
    doc['election'] = '2026 Republican town committee cycle; municipal source dates vary'
    doc['sources'] = original['sources'] + [
        {'url': BYLAWS_URL,
         'title': 'Woodbury RTC rules adopted April 10, 2025; handwritten filing and effective dates both read February 25, 2026, while printed text says effective 60 days after filing; 15 at-large voting members',
         'type': 'rules', 'as_of': '2026-02-25', 'sha256': BYLAWS_SHA},
        {'url': ROSTER_URL,
         'title': 'Woodbury RTC Who’s Who: ten explicit voting members and four officers; undated page checked November 28, 2026',
         'type': 'roster', 'as_of': CHECKED, 'sha256': ROSTER_SHA},
        {'url': REGION_URL,
         'title': 'Connecticut OPM municipality directory: Woodbury in Naugatuck Valley Planning Region',
         'type': 'directory', 'as_of': CHECKED},
    ]
    doc['precincts'] = original['precincts'] + [{
        'name': 'Woodbury Republican Town Committee at-large voting members',
        'seats': [
            {'seat': f'Member {i}', 'status': 'filled', 'holder': name,
             'source_url': ROSTER_URL, 'source_checked_at': CHECKED}
            for i, name in enumerate(MEMBERS, 1)
        ] + [{'seat': f'Member {i}', 'status': 'unknown'} for i in range(11, 16)],
    }]
    doc['totals'] = {**original['totals'],
                     'precincts': original['totals']['precincts'] + 1,
                     'seats': original['totals']['seats'] + 15,
                     'filled': original['totals']['filled'] + 10,
                     'unknown': original['totals']['unknown'] + 5}
    doc['coverage_note'] = original['coverage_note'] + (
        ' Woodbury’s posted bylaws establish 15 at-large voting positions; '
        'the current party directory explicitly identifies ten members. Five voting '
        'positions remain occupancy-unverified. Other towns are still uncounted.')
    doc['notes'] = original['notes'] + (
        ' Woodbury’s posted bylaws distinguish 15 voting members from up to ten alternates, '
        'nonvoting ex officio members, and officers, who need not occupy voting positions. '
        'The cover page has conflicting effective-date wording: handwritten February 25, '
        '2026 and printed 60 days after the February 25 filing; the precise effective '
        'date is therefore unresolved, but both dates predate this November 28 check. '
        'The undated party directory checked November 28, 2026 explicitly identifies '
        'ten people as members, recorded here as filled. Four named officers and one '
        'state representative appear separately and are not assumed to occupy additional '
        'voting positions. The directory does not prove whether the other five voting '
        'positions are vacant or filled by people omitted from the page.')
    doc['verified_leadership'] = [
        {'role': role, 'name': name, 'source_url': ROSTER_URL,
         'checked_at': CHECKED} for role, name in OFFICERS]
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roster_html', type=Path)
    parser.add_argument('bylaws_pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    roster = checked(args.roster_html, ROSTER_SHA)
    bylaws = checked(args.bylaws_pdf, BYLAWS_SHA)
    rows = roster_rows(roster)
    if len(rows) != 16 or [name for name, _ in rows[4:15] if name != 'Tom Benedetto'] != MEMBERS:
        raise ValueError('Woodbury party member directory changed')
    if rows[:4] != [(name, {'Chair': 'Chairman'}.get(role, role)) for role, name in OFFICERS]:
        raise ValueError('Woodbury party officers changed')
    dennis_card = roster.decode('utf-8').split('Dennis Roberts', 1)[1].split('Tom Benedetto', 1)[0]
    if 'Member of the Woodbury Republican Town Committee.' not in dennis_card:
        raise ValueError('Dennis Roberts is no longer explicitly identified as a member')
    if not rows[4][1].startswith('Candidate Recruitment') or \
            not rows[6][1].startswith('Member,') or \
            any(not role.startswith('Member') for _, role in rows[7:15]) or \
            rows[15][1] != 'CT State Representative':
        raise ValueError('Woodbury directory member roles changed')
    text = subprocess.run(['pdftotext', '-layout', str(args.bylaws_pdf), '-'],
                          check=True, capture_output=True, text=True).stdout
    if not re.search(r'shall consist\s+o\s*f\s+fifteen\s*\(15\)\s+voting members', text, re.I) or \
            not re.search(r'u\s*p\s+t\s*o\s+ten\s*\(10\)\s+alternate', text, re.I):
        raise ValueError('Woodbury bylaw allocation changed')
    if len(bylaws) < 1000:
        raise ValueError('Woodbury bylaws PDF is unexpectedly short')

    current = json.loads(TARGET.read_text())
    if any(p['name'].startswith('Woodbury Republican Town Committee') for p in current['precincts']):
        expected_seats = [
            {'seat': f'Member {i}', 'status': 'filled', 'holder': name,
             'source_url': ROSTER_URL, 'source_checked_at': CHECKED}
            for i, name in enumerate(MEMBERS, 1)
        ] + [{'seat': f'Member {i}', 'status': 'unknown'} for i in range(11, 16)]
        expected_leaders = [
            {'role': role, 'name': name, 'source_url': ROSTER_URL,
             'checked_at': CHECKED} for role, name in OFFICERS]
        if current['method'] != 'roster' or current['election'] != '2026 Republican town committee cycle; municipal source dates vary' or \
                current['totals']['seats'] != 89 or current['totals']['filled'] != 10 or \
                current['totals']['unknown'] != 79 or \
                current['precincts'][-1] != {
                    'name': 'Woodbury Republican Town Committee at-large voting members',
                    'seats': expected_seats} or \
                current.get('verified_leadership') != expected_leaders or \
                any(next((s for s in current['sources'] if s['url'] == url), {}).get('sha256') != digest
                    for url, digest in ((ROSTER_URL, ROSTER_SHA), (BYLAWS_URL, BYLAWS_SHA))):
            raise ValueError('Stored Woodbury seat inventory differs from reviewed evidence')
    else:
        if current['county'] != 'Naugatuck Valley Planning Region' or \
                current['totals'] != {'precincts': 4, 'seats': 74, 'filled': 0,
                                      'empty': 0, 'empty_no_filer': 0, 'unknown': 74}:
            raise ValueError('Existing region record needs manual reconciliation')
        if not args.write:
            raise ValueError('Woodbury evidence reviewed; rerun with --write')
        TARGET.write_text(json.dumps(expected_record(current), indent=1) + '\n')
    print('Woodbury CT: 15 voting positions, 10 explicitly listed members; 5 occupancy unknown')


if __name__ == '__main__':
    main()
