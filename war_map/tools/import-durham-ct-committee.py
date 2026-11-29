#!/usr/bin/env python3
"""Verify Durham CT's 2026 RTC allocation and add it to its planning region.

Usage: python3 -I war_map/tools/import-durham-ct-committee.py NOTICE.pdf RULES.pdf
The notice is the January 2026 Town Clerk legal notice; rules are the filed
July 2022 Durham Republican rules. The certificate endorses candidates, but
neither document proves final occupancy or a vacancy.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'states/ct/committee/lower-connecticut-river-valley-planning-region.json'
NOTICE_URL = 'https://municipal-documents.s3.amazonaws.com/uploads/durham-ct/elections/subpages/275/rich_text_field_file/17703911652/2026%20Town%20Committee%20Endorsement%20Legal%20Notice.pdf'
RULES_URL = 'https://municipal-documents.s3.amazonaws.com/uploads/durham-ct/elections/subpages/275/rich_text_field_file/16909030671/2022%20Durham%20Republican%20Party%20Rules.pdf'
CERT_URL = 'https://municipal-documents.s3.amazonaws.com/uploads/durham-ct/elections/subpages/275/rich_text_field_file/17703912981/2026%20Republican%20Cert%20of%20Party%20Endorsement.pdf'
EXPECTED = {
    'notice': '4fefbea90f2954590c3fa6c529799dabd3cb52011b1bfacaded5f8a330ca6d8e',
    'rules': '3ca99efeb552ed53973f059d0fd8eefd235fb3983babc574cbc85f8fbf6c2077',
}


def read_pdf(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f'Source snapshot changed: {path}')
    return subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)


def build(notice, rules):
    legal = read_pdf(notice, EXPECTED['notice']).split('\f')[1]
    if 'Durham Republican Town Committee' not in legal:
        raise ValueError('Republican notice missing')
    if not re.search(r'NUMBER TO BE\s+POLITICAL.*?ELECTED.*?40\s+36\s+Republican', legal, re.S):
        raise ValueError('Expected 40 authorized and 36 endorsed')
    rule = ' '.join(read_pdf(rules, EXPECTED['rules']).split())
    if 'no more than thirty (30) Regular Members' not in rule or 'no more than ten (10) Alternate Members' not in rule:
        raise ValueError('Durham regular/alternate rule changed')
    doc = json.loads(OUT.read_text())
    if any(p['name'].startswith('Durham ') for p in doc['precincts']):
        doc['precincts'] = [p for p in doc['precincts'] if not p['name'].startswith('Durham ')]
    doc['precincts'].append({'name': 'Durham Republican Town Committee at-large', 'seats': [
        *({'seat': f'Regular member {n}', 'status': 'unknown'} for n in range(1, 31)),
        *({'seat': f'Alternate member {n}', 'status': 'unknown'} for n in range(1, 11)),
    ]})
    doc['sources'] = [s for s in doc['sources'] if s['url'] not in (NOTICE_URL, RULES_URL, CERT_URL)] + [
        {'url': NOTICE_URL, 'title': 'Durham Town Clerk January 15, 2026 Republican town committee notice: 40 positions, 36 endorsed', 'type': 'candidate_listing', 'as_of': '2026-01-15', 'sha256': EXPECTED['notice']},
        {'url': RULES_URL, 'title': 'Durham Republican rules, filed July 2022: up to 30 regular and 10 alternate members', 'type': 'rules', 'as_of': '2022-07-21', 'sha256': EXPECTED['rules']},
        {'url': CERT_URL, 'title': 'Durham Republican 2026 certificate of party endorsement: 30 regular and six alternate candidates', 'type': 'candidate_listing', 'as_of': '2026-01-09', 'sha256': '83c9c5ebf8a1fc03b737b2e54e5e2d94edbb4fd8f59377e5230b97cc30744896'},
    ]
    doc['totals'] = {'precincts': len(doc['precincts']), 'seats': sum(len(p['seats']) for p in doc['precincts']),
                     'filled': 0, 'empty': 0, 'empty_no_filer': 0,
                     'unknown': sum(len(p['seats']) for p in doc['precincts'])}
    doc['coverage'] = 'partial'
    doc['coverage_note'] = ('Clinton, Durham, Essex, Killingworth, and Old Saybrook town committee allocations are inventoried '
                            '(35, 40, 35, 45, and 48 positions). Other Lower Connecticut River Valley towns are not included.')
    addition = ('Durham Town Clerk\'s January 15, 2026 notice specifies 40 Republican town committee positions to be elected '
                'and 36 party-endorsed candidates. The filed local rules permit up to 30 regular and 10 alternate members; '
                'the 2026 certificate lists 30 regular and six alternates. The notice does not establish final election or '
                'current membership, so all 40 positions remain unknown; four unendorsed positions are not asserted vacant.')
    if addition not in doc['notes']:
        doc['notes'] += ' ' + addition
    doc['checked_at'] = '2026-11-28'
    return doc


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: import-durham-ct-committee.py NOTICE.pdf RULES.pdf')
    result = build(Path(sys.argv[1]), Path(sys.argv[2]))
    OUT.write_text(json.dumps(result, indent=2) + '\n')
    print('Durham CT: 40 authorized RTC positions, all occupancy unknown; region remains partial')
