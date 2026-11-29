#!/usr/bin/env python3
"""Verify Berks 2026 election-date empty seats against the official report and party rule.

Usage: python3 -I war_map/tools/committee/verify-berks-2026-threshold.py RESULTS.pdf BYLAWS.pdf
The reviewed source editions are pinned. For a later election, review the new
bylaws and results, update the digests and date, then rerun the PA refresh flow.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
RESULTS_SHA = 'e422cc4332c5391a3d8dbffaf865e4898d1abcab857ca99df05bafe3b8ade08d'
BYLAWS_SHA = 'fd25e3b85d40c830f6502bbbe0226fa7ed34850d51712bf309b8d3ff4fdb836d'


def pinned_text(path, digest):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, f'Source changed: {path}'
    return subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)


def main(results_pdf, bylaws_pdf):
    results = pinned_text(results_pdf, RESULTS_SHA)
    bylaws = pinned_text(bylaws_pdf, BYLAWS_SHA)
    assert 'OFFICIAL RESULTS' in results and '2026 General Primary' in results
    assert 'Committeeperson candidates can be elected with a minimum of ten votes.' in bylaws

    headings = list(re.finditer(
        r'(?m)^\s*(REP County Committee(?:man|woman|person) [^\n]+)\s*$', results
    ))
    blocks = {
        heading.group(1).strip(): results[heading.end():headings[i + 1].start() if i + 1 < len(headings) else len(results)]
        for i, heading in enumerate(headings)
    }
    county = json.loads((ROOT / 'committee/berks.json').read_text())
    checked = {'empty': 0, 'unknown': 0}
    for row in county['precincts']:
        for seat in row['seats']:
            if seat['status'] not in checked:
                continue
            title = f"REP County {seat['seat']} {row['name']}"
            assert title in blocks, f'Missing contest: {title}'
            match = re.search(r'(?m)^Write-In Totals\s+(\d+)\b', blocks[title])
            assert match, f'Missing write-in total: {title}'
            votes = int(match.group(1))
            if seat['status'] == 'empty':
                assert votes < 10, f'Empty seat has at least ten aggregate write-ins: {title}'
            else:
                assert votes >= 10, f'Unknown seat has fewer than ten aggregate write-ins: {title}'
            checked[seat['status']] += 1
    assert checked == {'empty': 431, 'unknown': 22}, checked
    print('Berks 2026 threshold verified:', checked)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
