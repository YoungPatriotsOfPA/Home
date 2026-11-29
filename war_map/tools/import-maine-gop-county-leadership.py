#!/usr/bin/env python3
"""Import partial Maine county GOP leadership from pinned state-party pages.

Save https://mainegop.com/party-resources-<county>-county/ as HTML files named
mainegop-<county>-2026.html in one directory and pass that directory here.
Each snapshot is pinned. Review the page, names, and role semantics before
changing a digest. This does not establish town delegate capacity or vacancies.
"""

import hashlib
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'states/me/committee'
CHECKED = '2026-11-28'
PAGES = {
    'androscoggin': ('216aaa2fa5359c4914bcc0629ea482d709f52c841e3e91f3ff22f956367e2a10',
                    [('Deb Coffin', 'CHAIR'), ('Jim Sorcek', 'Vice Chair'), ('Phyllis Brannon', 'Secretary'), ('Bob Reed', 'Treasurer'), ('', 'Events Coordinator')]),
    'aroostook': ('1b3b1962db88ea2c800de536e6904b6fafbf988cbe80eb40e25699baed4b5d73',
                  [('Chris Lydon', 'CHAIR'), ('Sheri Anderson', 'Vice Chair'), ('John Shaw', 'Secretary'), ('Sheri Anderson', 'Treasurer'), ('', 'Events Coordinator')]),
    'franklin': ('9de84f90c8b3793b5acd57a98f615434a20cf786e820019bc71da745450ecbc8',
                 [('Jake Ducharme', 'CHAIR'), ('Patrick Vickers', 'Vice Chair'), ('Louise Hiltz', 'Secretary'), ('Bruce Turcotte', 'Treasurer'), ('', 'Events Coordinator')]),
    'hancock': ('922210d33aac420e34b19a5c8fd645005a70eee3bde9a30e88eba305523aaa43',
                [('Cheryl Hewes', 'CHAIR'), ('Stan Leach', 'Vice Chair'), ('Sandra Gray', 'Secretary'), ('Melinda Workman', 'Treasurer'), ('Shawna Hardison', 'Finance Chair')]),
    'kennebec': ('4fc498fe780b332d933ba4c9ac5423c23ae3c3d6473fd21a7849775992a7e5c4',
                 [('Gary Bush', 'CHAIR'), ('Michelle Dale', 'Vice Chair'), ('Maeann Bush', 'Secretary'), ('Liz Mahaleris', 'Treasurer'), ('', 'Events Coordinator')]),
    'knox': ('a4ed17f7a1dda6ebf5b3a14e97ca64ffb9700dfaea011843c9ccbae4864857ee',
             [('Heather Sprague', 'CHAIR'), ('Cory Raymond', 'Vice Chair'), ('Margaret St. Pierre', 'Secretary'), ('VACANT', 'Treasurer'), ('', 'Events Coordinator')]),
    'oxford': ('538c27a5bca65f59154adf2b1ba083464dfee93775da79d0b9ffe7ca5f38f8a9',
               [('Benjamin Dolloff', 'CHAIR'), ('Gino Valeriani', 'Vice Chair Central Region'), ('Caleb Ness', 'Vice Chair Southern Region'), ('Joe Martin', 'Vice Chair Northern Region'), ('Donald Mosher', 'Communications Director'), ('Wendy Turner', 'Secretary'), ('Wendy Coffin', 'Treasurer')]),
    'piscataquis': ('96726abdb77056a46374b5a9efef1d11adce606749bc14bd0beeb1e361d44915',
                    [('Trisha White', 'CHAIR'), ('VACANT', 'Vice Chair'), ('Bil Weidner', 'Secretary'), ('Barbara Olmstead', 'Treasurer'), ('', 'Events Coordinator')]),
    'sagadahoc': ('5b4c678434b61091fd73e4f50066fddcd24a4e0c12a783a1d2ace813735c3920',
                  [('Nancy Hamlin', 'CHAIR'), ('Brandon McBride', 'Vice Chair'), ('Wendy Wright', 'Secretary'), ('Craig Caffrey', 'Treasurer')]),
    'somerset': ('b852e58d8ca64643ae3da4b28fa82e89f2fb0119533a52f2e30d7cd849b2b6f8',
                 [('Derek Chretien', 'CHAIR'), ('Hon. Shelley Rudnicki', 'Vice Chair'), ('Roxann Hawes', 'Secretary'), ('Priscilla Jones', 'Treasurer'), ('', 'Events Coordinator')]),
    'waldo': ('96ad6f07954ff54a74ebc16abca9bd46ca34fad6eeb16cf9a68bf31aed2c20a3',
              [('Kristi Philbrook', 'CHAIR'), ('Robert Sousa', 'Vice Chair'), ('Jane Moffitt', 'Secretary'), ('Melody Holmes', 'Treasurer'), ('', 'Events Coordinator')]),
}


def leadership_pairs(raw):
    text = raw.decode('utf-8', errors='replace')
    pairs = re.findall(r'<h4 class="ui-e-title">(.*?)</h4><div class="ui-e-subtitle">(.*?)</div>', text, re.S)
    clean = lambda value: html.unescape(re.sub(r'<[^>]+>', '', value)).strip()
    return [(clean(name), clean(role)) for name, role in pairs]


def build(slug, digest, pairs):
    url = f'https://mainegop.com/party-resources-{slug}-county/'
    seats = []
    for name, role in pairs:
        if role == 'Events Coordinator' and not name:
            continue  # Unfilled ancillary listing does not establish a county committee seat.
        status = 'unknown' if not name or name.upper() == 'VACANT' else 'filled'
        seat = {'seat': 'Chair' if role == 'CHAIR' else role, 'status': status,
                'source_url': url, 'source_checked_at': CHECKED}
        seats.append(seat)
    n = len(seats)
    filled = sum(seat['status'] == 'filled' for seat in seats)
    county = slug.title()
    return {
        'county': f'{county} County', 'checked_at': CHECKED, 'method': 'roster',
        'election': 'County party leadership; full municipal-delegate cycle unverified',
        'as_of': CHECKED,
        'sources': [{'url': url, 'title': f'Maine GOP {county} County leadership page; publication date not stated',
                     'type': 'roster', 'as_of': CHECKED, 'sha256': digest}],
        'precincts': [{'name': 'County party leadership roles displayed by state party', 'seats': seats}],
        'totals': {'precincts': 1, 'seats': n, 'filled': filled, 'empty': 0,
                   'empty_no_filer': 0, 'unknown': n - filled},
        'coverage': 'partial',
        'coverage_note': f'The state GOP page displays {filled} named county leadership roles among {n} listed roles counted here. The page is undated; any VACANT label is unknown, not a verified current vacancy. Municipal delegate seats, full capacity, and vacancies are unverified.',
        'notes': 'Roles are current page display at the check date, not an election certification. An unnamed Events Coordinator listing is excluded as an ancillary role. The county committee may contain additional voting delegates from municipalities; no countywide capacity or vacancy inference is made.',
    }


def main(directory):
    directory = Path(directory)
    for slug, (digest, expected) in PAGES.items():
        raw = (directory / f'mainegop-{slug}-2026.html').read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest, f'{slug} page changed; review before updating'
        actual = leadership_pairs(raw)
        assert actual == expected, f'{slug} role list changed; review before updating'
        doc = build(slug, digest, actual)
        target = BASE / f'{slug}-county.json'
        if target.exists():
            current = json.loads(target.read_text())
            assert current['sources'][0].get('sha256') == digest, f'{slug} source edition differs'
        target.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
        print(slug, doc['totals']['filled'], 'filled,', doc['totals']['unknown'], 'unknown partial roles')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: import-maine-gop-county-leadership.py <snapshot-directory>'
    main(sys.argv[1])
