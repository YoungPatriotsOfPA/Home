#!/usr/bin/env python3
"""Verify Boston's 2024 Republican ward committee election results.

Download the city's Republican ward-committee PDF, then run this script with
its path. Add --write to update Suffolk County. These are 2024 election
winners, not a current committee membership roster.
"""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ma/committee/suffolk-county.json'
URL = ('https://search.boston.gov/sites/default/files/file/2024/04/'
       '114%20-%202024%20-%2003-05-24%20-%20Republican%20Ward%20Committee%20-%20All%20wards.pdf')
SHA256 = '42b30c0d34539c44fdf421592d4bf59338a9794a850813ae131e2ccdf0d561cb'
WINNERS = {
    1: [('VERA E. CARDUCCI', 405), ('STERLING J. SOBEY', 230),
        ('JOSEPH E. STEFFANO, JR.', 331), ('DOMENIC GEORGE AMARA', 331),
        ('MICHAEL PALERMO', 338), ('CHRISTOPHER J. MORTON', 259),
        ('LESLIE C. WORDSWORTH', 259), ('RACHEL MISELMAN', 107)],
    2: [('BARBARA T. BUSH', 527), ('ANDREW WILLIAM GROH', 448),
        ('WILLIAM S. KUTTNER', 417), ('SCOTT CLAYTON HALDANE', 418)],
    8: [('ROY A. OWENS, SR.', 63)],
    20: [('MICHAEL C. RENOLA', 755), ('STEPHEN A. MORRIS', 1072),
         ('THOMAS LEE RICKETTS', 1071), ('ANDREW JOHN FAY', 825),
         ('KRISTINA KAYE KARPOVICH', 1034), ('MICHAEL G. KALAMBOKIS', 691),
         ('PRISCILLA M. RUZZO', 736), ('FRANCIS E. BINGHAM', 805),
         ("SARA D'ALOIA", 711)],
    22: [('BENNY B. LEE', 301), ('BRANDON JEESING LEE', 281),
         ('MARY A. CONLON', 356), ('PATRICIA A. DUFFY', 406)],
}
ALL_OTHERS = {1: 65, 2: 25, 8: 7, 20: 147, 22: 31}


def verify_pdf(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Boston PDF SHA-256 changed; review the source again')
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], text=True)
    pages = text.split('\f')
    for ward, winners in WINNERS.items():
        matches = [page for page in pages if re.search(
            rf'VOTE FOR UP TO\s+\d+\s+- WARD\s+{ward}\b', page)]
        if len(matches) != 1:
            raise ValueError(f'Expected one Boston Ward {ward} result page')
        page = matches[0]
        capacity = int(re.search(r'VOTE FOR UP TO\s+(\d+)', page).group(1))
        if len(winners) > capacity:
            raise ValueError(f'Ward {ward} exceeds authorized seats')
        candidate_block = page.split('CANDIDATES', 1)[1].split('ALL OTHERS', 1)[0]
        for name, votes in winners:
            if not re.search(rf'(?m)^{re.escape(name)}\s+(?:\d+\s+)+{votes}\s*$', candidate_block):
                raise ValueError(f'Boston Ward {ward} result changed: {name}')
        other_line = next((line for line in page.splitlines()
                           if line.strip().startswith('ALL OTHERS')), None)
        if other_line is None or int(other_line.split()[-1]) != ALL_OTHERS[ward]:
            raise ValueError(f'Boston Ward {ward} aggregate write-in total changed')
        if min(votes for _, votes in winners) <= ALL_OTHERS[ward]:
            raise ValueError(f'Boston Ward {ward} write-ins could affect a named winner')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    verify_pdf(args.pdf)
    county = json.loads(COUNTY.read_text())
    by_name = {unit['name']: unit for unit in county['precincts']}
    for ward, winners in WINNERS.items():
        unit = by_name[f'Boston Ward {ward}']
        seats = unit['seats']
        if len(winners) > len(seats) or any(
                seat['status'] not in ('filled', 'unknown') or
                (seat['status'] == 'filled' and (
                    i >= len(winners) or seat.get('source_url') != URL or
                    seat.get('holder') != winners[i][0]))
                for i, seat in enumerate(seats)):
            raise ValueError(f'Boston Ward {ward} has later evidence; reconcile manually')
        for i, seat in enumerate(seats):
            if i < len(winners):
                seat.update(status='filled', holder=winners[i][0],
                            source_url=URL, source_checked_at='2026-11-28')
            else:
                seat.clear()
                seat.update(seat=f'Member {i + 1}', status='unknown')
    county['sources'] = [source for source in county['sources'] if source['url'] != URL]
    county['sources'].append({
        'url': URL,
        'title': 'City of Boston March 5, 2024 Republican presidential-primary ward committee results: 26 named candidates exceed all other votes in their wards',
        'type': 'results', 'as_of': '2024-03-05', 'sha256': SHA256,
    })
    county['checked_at'] = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    county['totals']['filled'] = sum(seat['status'] == 'filled' for unit in county['precincts'] for seat in unit['seats'])
    county['totals']['unknown'] = county['totals']['seats'] - county['totals']['filled']
    county['coverage_note'] = ('All 2024 election ward/town committee position capacities are listed. '
                               'Named election winners are verified at their source date; later membership changes are unverified.')
    marker = ' Boston city result check: '
    county['notes'] = county['notes'].split(' Boston official result check: ')[0].split(marker)[0] + marker + (
        'The city-published March 5, 2024 Republican presidential-primary result names '
        '26 candidates across Wards 1, 2, 8, 20 and 22. Each received more votes '
        'than all unidentified write-ins combined in that ward, and the number of '
        'named candidates is below its authorized capacity; all 26 therefore won '
        'election seats. Unidentified write-ins and later committee changes leave '
        'the other Boston positions unknown, not verified vacant.')
    print(json.dumps({'boston_named_winners': sum(map(len, WINNERS.values())),
                      'suffolk_filled': county['totals']['filled'],
                      'suffolk_unknown': county['totals']['unknown']}))
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=1) + '\n')


if __name__ == '__main__':
    main()
