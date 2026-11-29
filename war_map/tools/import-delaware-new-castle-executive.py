#!/usr/bin/env python3
"""Legacy New Castle County GOP importer; fail closed on the newer inventory.

Usage: python3 -I war_map/tools/import-delaware-new-castle-executive.py \
  BYLAWS.pdf COLONIAL.html WESTERN.html NORTHERN_PRESS.pdf

The county inventory now has 19 positions: five executive voting roles and
seven Colonial district chair/vice-chair pairs. This older four-source importer
cannot reproduce those district roles. It refuses to overwrite the newer file;
obtain a current public Colonial district roster before replacing this script.
"""

import json
from datetime import datetime
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'states/de/committee/new-castle-county.json'
BYLAWS = 'https://degop.gop/wp-content/uploads/sites/34/2025/10/2021-Delaware-State-Party-Bylaws.pdf'
COLONIAL = 'https://www.crrde.com/executive-committee'
WESTERN = 'https://westerngop.org/'
NORTHERN = 'https://nnccrrc.com/'
NORTHERN_PRESS = 'https://nnccrrc.com/press-releases/northern-gop-press-release-jan-2026.pdf'


def pdf_text(path):
    return subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)


def build(paths):
    if len(paths) != 4:
        raise ValueError('Provide bylaws PDF, Colonial HTML, Western HTML, and Northern press PDF')
    bylaws, colonial, western, northern_press = paths
    rule = ' '.join(pdf_text(bylaws).split())
    if ('ARTICLE XIV. NEW CASTLE COUNTY COMMITTEE' not in rule
            or 'three regional chairs in New Castle County' not in rule
            or 'one member who serves at the pleasure of the State Chair' not in rule
            or 'all five members of the Executive Committee' not in rule):
        raise ValueError('Posted Article XIV does not match the five-member allocation')
    if 'Nick Kubin' not in colonial.read_text(errors='ignore'):
        raise ValueError('Colonial chair not found')
    if 'Laura R. DelPercio' not in western.read_text(errors='ignore'):
        raise ValueError('Western chair not found')
    if 'Brent Burdge, Chair, Northern New' not in pdf_text(northern_press):
        raise ValueError('Northern chair not found in dated party release')
    doc = json.loads(OUT.read_text())
    baseline = [p for p in doc['precincts'] if p['name'].startswith('Colonial Region, Representative District ')]
    if doc.get('totals', {}).get('seats') != 12 or len(baseline) != 7 or sum(len(p['seats']) for p in baseline) != 7:
        raise ValueError(
            'Refusing to overwrite the newer 19-position New Castle inventory with this obsolete '
            '12-position importer. The live Colonial region page no longer visibly lists its '
            'district chair/vice-chair pairs. Obtain and review a current public district roster '
            'before rebuilding this county file.'
        )
    doc['precincts'] = baseline + [{
        'name': 'New Castle County Executive Committee',
        'seats': [
            {'seat': 'Northern regional chair', 'status': 'filled'},
            {'seat': 'Western regional chair', 'status': 'filled'},
            {'seat': 'Colonial regional chair', 'status': 'filled'},
            {'seat': 'State chair appointee', 'status': 'unknown'},
            {'seat': 'Member selected by regional chairs', 'status': 'unknown'},
        ],
    }]
    checked = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    doc['checked_at'] = checked
    doc['as_of'] = checked
    doc['seats_per_precinct'] = None
    additions = [
        (BYLAWS, 'Delaware Republican Party posted 2021 rules, Article XIV: five New Castle County Executive Committee voting members', 'rules'),
        (COLONIAL, 'Colonial Region current elected officers', 'roster'),
        (WESTERN, 'Western New Castle Region current chairwoman', 'roster'),
        (NORTHERN, 'Northern New Castle Region current chair', 'roster'),
        (NORTHERN_PRESS, 'Northern New Castle Region January 15, 2026 press release naming its chair', 'roster'),
    ]
    existing = {s['url']: s for s in doc['sources']}
    for url, title, kind in additions:
        existing[url] = {'url': url, 'title': title, 'type': kind, 'as_of': checked}
    doc['sources'] = list(existing.values())
    doc['totals'] = {'precincts': 8, 'seats': 12, 'filled': 6, 'empty': 4,
                     'empty_no_filer': 0, 'unknown': 2}
    doc['coverage'] = 'partial'
    doc['coverage_note'] = (
        'The state party\'s posted 2021 rules specify five voting positions on the New Castle County '
        'Executive Committee: three regional chairs and two selected members. Current region pages name '
        'all three chairs; the two selected members are unverified. Seven separately sourced Colonial '
        'representative-district chair positions are also listed (three filled, four marked open). '
        'These are distinct offices, not a count of distinct people. Northern and Western district '
        'leaders, election-district members, other regional officers, and any rule changes after 2021 '
        'are not fully inventoried.'
    )
    doc['notes'] = (
        'The three current region chair listings and Article XIV were checked ' + checked + '. '
        'The Northern chair is also named in a dated January 2026 party release. '
        'Four Colonial district chair positions are marked open on the region page; this is not a '
        'countywide vacancy estimate. The five executive voting positions can overlap in people with '
        'other party roles, so each role is counted once here and no unique-person count is asserted.'
    )
    return doc


if __name__ == '__main__':
    result = build([Path(p) for p in sys.argv[1:]])
    OUT.write_text(json.dumps(result, indent=2) + '\n')
    print('New Castle DE: 5 county executive positions (3 filled, 2 unknown); partial county')
