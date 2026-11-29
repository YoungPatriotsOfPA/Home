#!/usr/bin/env python3
"""Reconcile Maine GOP's Penobscot officers with its partial county record.

Save https://mainegop.com/party-resources-penobscot-county/ as HTML, then run
python3 -I war_map/tools/import-penobscot-me-leadership.py page.html [--write].
The page is undated and gives no municipal delegate allocation or vacancies.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'states/me/committee/penobscot-county.json'
URL = 'https://mainegop.com/party-resources-penobscot-county/'
HASH = '328433b00ffd8e629d17d194a10719f4494efd331289ee02d2062216ff7f2dc2'
EXPECTED = [('Arthur Nickerson', 'CHAIR'), ('Laura McIntyre', 'Vice Chair'),
            ('Anne Nickerson', 'Secretary'), ('Bob Cote, Jr.', 'Treasurer'),
            ('', 'Events Coordinator')]
CHECKED = '2026-11-28'


def leadership_pairs(raw):
    import html
    import re
    text = raw.decode('utf-8', errors='replace')
    pairs = re.findall(r'<h4 class="ui-e-title">(.*?)</h4><div class="ui-e-subtitle">(.*?)</div>', text, re.S)
    clean = lambda value: html.unescape(re.sub(r'<[^>]+>', '', value)).strip()
    return [(clean(name), clean(role)) for name, role in pairs]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    raw = args.page.read_bytes()
    if hashlib.sha256(raw).hexdigest() != HASH:
        raise ValueError('Maine GOP Penobscot page changed; review its roster before updating')
    if leadership_pairs(raw) != EXPECTED:
        raise ValueError('Penobscot roles changed from the reviewed snapshot')
    county = json.loads(TARGET.read_text())
    if county['county'] != 'Penobscot County' or county['coverage'] != 'partial':
        raise ValueError('Penobscot inventory needs manual reconciliation')
    seats = [{'seat': 'Chair' if role == 'CHAIR' else role, 'status': 'filled',
              'source_url': URL, 'source_checked_at': CHECKED}
             for name, role in EXPECTED if name]
    expected = {'precincts': 1, 'seats': 4, 'filled': 4, 'empty': 0,
                'empty_no_filer': 0, 'unknown': 0}
    existing = [{'name': 'County party leadership roles displayed by state party', 'seats': seats}]
    if county['precincts'] and county['precincts'] != existing:
        raise ValueError('Existing seat inventory needs manual reconciliation')
    if not args.write:
        if county['precincts'] != existing or county['totals'] != expected:
            raise ValueError('Penobscot partial leadership record differs from the reviewed page')
        print('Penobscot: 4 named county officers; municipal delegate capacity and occupancy unverified')
        return
    county.update({'method': 'roster',
                   'election': 'County party leadership; 2026 municipal-delegate cycle unverified',
                   'as_of': CHECKED,
                   'precincts': existing,
                   'totals': expected,
                   'coverage_note': 'The undated state GOP page names four county officers, checked November 28, 2026. The 2026 municipal caucus outcome, full delegate capacity, current membership, and vacancies remain unverified.',
                   'notes': 'The state party page displays four named leadership roles. Its unnamed Events Coordinator listing is excluded as an ancillary role. The 2026 caucus notice does not report results. These four roles are a partial leadership snapshot, not a complete county committee or certified current roster.'})
    county['sources'] = [s for s in county['sources'] if s['url'] != URL]
    county['sources'].append({'url': URL,
                              'title': 'Maine GOP Penobscot County leadership page; publication date not stated',
                              'type': 'roster', 'as_of': CHECKED, 'sha256': HASH})
    TARGET.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    print('Wrote Penobscot: 4 named officers; all municipal delegate seats remain unverified')


if __name__ == '__main__':
    main()
