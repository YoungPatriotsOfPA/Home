#!/usr/bin/env python3
"""Import Montgomery County's 2026 election districts as a GOP seat minimum.

Save the county's official 2026 June primary HTML from SOURCE_URL, review its
Comptroller table, then pass that snapshot to this script. A changed snapshot
must be reviewed before updating the pinned SHA-256 digest.
"""

import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = 'https://www.montgomerycountyny.gov/documents/boe/electionresults/202606Primary.html'
SOURCE_SHA = 'c19454a482011bf0e678f426567131aff887bb6a58fa4f135b8af95406b6da50'
GENERAL_URL = 'https://www.montgomerycountyny.gov/documents/boe/electionresults/2026general.pdf'
GENERAL_SHA = '41ac50038ac77c671992bbe62823a43b5cedf49b276f58f0037d3e826103fef5'
LAW_URL = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
TARGET = ROOT / 'states/ny/committee/montgomery-county.json'


def main(path, general_path):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SOURCE_SHA, 'Official result changed; review before importing'
    page = raw.decode('utf-8', errors='replace')
    assert '<title>Official Results - 2026 Primary Election</title>' in page
    assert 'June 23, 2026 - Official Results' in page
    first = page.split('<h2><a name="COMP"></a>Comptroller', 1)
    assert len(first) == 2
    body = first[1].split('<tbody>', 1)[1].split('</tbody>', 1)[0]
    names = []
    for row in re.findall(r'<tr>(.*?)</tr>', body, flags=re.S):
        cells = re.findall(r'<td>(.*?)</td>', row, flags=re.S)
        if not cells:
            continue
        name = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', '', cells[0]))).strip()
        if name.upper() == 'TOTAL':
            continue
        assert len(cells) == 5 and name
        names.append(name)
    assert len(names) == 33 and len(set(names)) == 33, 'Expected 33 unique current districts'
    general_raw = Path(general_path).read_bytes()
    assert hashlib.sha256(general_raw).hexdigest() == GENERAL_SHA, 'November report changed; review before importing'
    general_text = subprocess.check_output(['pdftotext', str(general_path), '-'], text=True)
    assert 'Montgomery, GE26 General Election, Nov 03, 2026' in general_text
    assert '33 precincts reported out of 33 total' in general_text
    seats = 2 * len(names)
    doc = {
        'county': 'Montgomery County',
        'checked_at': '2026-11-28',
        'method': 'seat_allocation',
        'election': '2026 Republican county committee cycle; membership unverified',
        'as_of': '2026-06-23',
        'seats_per_precinct': 2,
        'sources': [
            {'url': LAW_URL, 'title': 'New York Election Law § 2-104: at least two county committee members per election district', 'type': 'rules', 'as_of': '2026-11-28'},
            {'url': SOURCE_URL, 'title': 'Montgomery County Board of Elections official June 23, 2026 primary result, 33 election districts in countywide Comptroller contest', 'type': 'results', 'as_of': '2026-06-23', 'sha256': SOURCE_SHA},
            {'url': GENERAL_URL, 'title': 'Montgomery County Board of Elections unofficial November 3, 2026 general result, also reporting 33 of 33 precincts', 'type': 'results', 'as_of': '2026-11-03', 'sha256': GENERAL_SHA},
        ],
        'precincts': [
            {'name': name, 'seats': [
                {'seat': 'Member 1', 'status': 'unknown'},
                {'seat': 'Member 2', 'status': 'unknown'},
            ]}
            for name in names
        ],
        'totals': {'precincts': len(names), 'seats': seats, 'filled': 0, 'empty': 0, 'empty_no_filer': 0, 'unknown': seats},
        'coverage': 'partial',
        'coverage_note': 'The county official June 2026 primary result lists 33 election districts in its countywide Comptroller contest; its November general report also shows 33 of 33 precincts. State law guarantees at least two Republican county committee positions per district, establishing 66 positions at minimum. County party rules may authorize more; current occupancy and vacancies are unverified.',
        'notes': 'The source documents election districts, not committee elections or current committee members. This is a statutory lower bound, not a certified full committee roster or vacancy count.',
    }
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Montgomery County:', len(names), 'election districts,', seats, 'minimum positions')


if __name__ == '__main__':
    assert len(sys.argv) == 3, 'Usage: import-montgomery-ny-minimum.py <official-primary.html> <unofficial-general.pdf>'
    main(sys.argv[1], sys.argv[2])
