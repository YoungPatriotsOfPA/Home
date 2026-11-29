#!/usr/bin/env python3
"""Add explicitly partial Vermont GOP county records from public sources.

Pass a saved copy of the Caledonia GOP People page. Its source edition and
first five leadership headings are pinned. The other counties are source
directories only: no seat, winner, or vacancy is inferred from a generic law
or from a party site without a roster. Review these links after reorganization.
"""

import hashlib
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'states/vt/committee'
CHECKED = '2026-11-28'
LAW = 'https://legislature.vermont.gov/statutes/fullchapter/17/045'
SOS = 'https://sos.vermont.gov/elections/election-info-resources/parties'
CAL_URL = 'https://www.caledoniacountyrepublicancommittee.com/people'
CAL_SHA = 'eab2b39b4af8b4016c8894ed6e40e1376ff1083beeaa2970f6d9e0663465ca9a'
CAL_HEADINGS = [
    'Christian Thompson- Chairman', 'Darcy Nelson- Vice Chairman',
    'Steven Dolgin- Treasurer', 'Kathy Newland- Secretary',
    'Kevin Powers- Fund Raising Chairman',
]
COUNTIES = {
    'addison': None,
    'essex': None,
    'franklin': None,
    'grand-isle': None,
    'orange': 'https://www.ocvtgop.org/organize',
    'orleans': None,
    'washington': 'https://www.washingtoncountyvtgop.org/about',
    'windham': None,
}


def source(url, title, kind):
    return {'url': url, 'title': title, 'type': kind, 'as_of': CHECKED}


def caledonia(path):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == CAL_SHA, 'Caledonia page changed; review before updating'
    headings = re.findall(r'<h3[^>]*class="caption-title[^>]*>(.*?)</h3>',
                          raw.decode('utf-8', errors='replace'), re.S)
    clean = lambda value: html.unescape(re.sub(r'<[^>]+>', '', value)).strip()
    assert [clean(value) for value in headings[:5]] == CAL_HEADINGS
    roles = ['Chair', 'Vice Chair', 'Treasurer', 'Secretary']
    seats = [{'seat': role, 'status': 'filled', 'source_url': CAL_URL,
              'source_checked_at': CHECKED} for role in roles]
    doc = {
        'county': 'Caledonia County', 'checked_at': CHECKED, 'method': 'roster',
        'election': 'County party leadership page; 2025 reorganization result unverified',
        'as_of': CHECKED,
        'sources': [dict(source(CAL_URL, 'Caledonia County GOP People page: four named county officers plus a separate fundraising chair; page date not stated', 'roster'), sha256=CAL_SHA),
                    source(LAW, 'Vermont Title 17 chapter 45: town delegates and county organization', 'rules')],
        'precincts': [{'name': 'County party officers displayed by party', 'seats': seats}],
        'totals': {'precincts': 1, 'seats': 4, 'filled': 4, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': 0},
        'coverage': 'partial',
        'coverage_note': 'The party page displays four named county officers. Its separate fundraising chair is excluded without proof of a voting county committee seat. Town delegate allocation, other members, full capacity, and vacancies remain unverified.',
        'notes': 'The roster page has no publication or reorganization date. Four roles are marked filled as displayed at the check date, not as certified election winners. Names are checked by the pinned importer but omitted from this state map.',
    }
    return doc


def directory(slug, url):
    county = slug.replace('-', ' ').title()
    sources = [source(SOS, 'Vermont Secretary of State party-organization directory; statewide guidance, not a county roster', 'source_directory'),
               source(LAW, 'Vermont Title 17 chapter 45: town and county committee organization; no county-specific allocation', 'rules')]
    if url:
        sources.insert(0, source(url, f'{county} County Republican party page; no current committee seat inventory or winner list', 'source_directory'))
    return {
        'county': f'{county} County', 'checked_at': CHECKED, 'method': 'none_found',
        'election': '2025 biennial party reorganization; county outcome unverified',
        'as_of': CHECKED, 'sources': sources, 'precincts': [],
        'totals': {'precincts': 0, 'seats': 0, 'filled': 0, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': 0},
        'coverage': 'partial',
        'coverage_note': 'A current county Republican committee delegate allocation, officer certification, roster, and vacancy count were not verified. Zero listed seats means no verified inventory, not zero committee positions.',
        'notes': 'State law explains town and county organization but does not identify this county’s current delegate count or membership. Any local party link is a source directory only.',
    }


def main(path):
    docs = {'caledonia': caledonia(path)}
    docs.update((slug, directory(slug, url)) for slug, url in COUNTIES.items())
    for slug, doc in docs.items():
        target = BASE / f'{slug}-county.json'
        output = json.dumps(doc, indent=2, ensure_ascii=False) + '\n'
        if target.exists():
            assert target.read_text() == output, f'{slug} existing record differs; review it'
        else:
            target.write_text(output)
        print(slug, doc['totals']['filled'], 'verified filled roles, partial')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: import-vermont-county-sources.py <caledonia-people.html>'
    main(sys.argv[1])
