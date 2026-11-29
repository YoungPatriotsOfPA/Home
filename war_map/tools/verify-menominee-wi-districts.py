#!/usr/bin/env python3
"""Check Menominee County's sole 2026 municipality against its seat inventory.

Download the cited Wisconsin Department of Revenue 2026 municipality PDF and run:
  python3 -I war_map/tools/verify-menominee-wi-districts.py municipalities.pdf
Recheck the statute, county population, and municipality table after elections.
The table cannot identify committee members or vacancies.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/wi/committee/menominee-county.json'
SHA256 = 'f97f261cbd5538c54e26c97c1381181a0e78aa61d8218c91e8afa9bbb1bb36cf'


def verify(pdf):
    actual = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if actual != SHA256:
        raise ValueError(f'Wisconsin municipality table SHA-256 changed: {actual}')
    body = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], check=True,
                          text=True, capture_output=True).stdout
    codes = re.findall(r'^2026\s+(72\d{3})\b', body, re.M)
    if codes != ['72001'] or not re.search(r'^2026\s+72001\s+\d+\s+TOWN OF\b', body, re.M):
        raise ValueError(f'Expected only Menominee County town code 72001; found {codes}')
    county = json.loads(COUNTY.read_text())
    if county['precincts'] != [{'name': 'Town of Menominee', 'seats': [
        {'seat': 'Election-district committeeman or committeewoman', 'status': 'unknown'}]}]:
        raise ValueError('Menominee map inventory differs from state table')
    if county['totals'] != {'precincts': 1, 'seats': 1, 'filled': 0, 'empty': 0,
                            'empty_no_filer': 0, 'unknown': 1} or county['coverage'] != 'full':
        raise ValueError('Menominee seat totals or coverage changed')
    print('Menominee County: one 2026 town matches pinned state table; occupant unknown')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: verify-menominee-wi-districts.py municipalities.pdf')
    verify(Path(sys.argv[1]))
