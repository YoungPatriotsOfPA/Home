#!/usr/bin/env python3
"""Mark unfilled Philadelphia seats with potentially qualifying write-ins unknown.

Pass the City Commissioners' 2026 division workbook and optionally --write.
The June winner list is preserved. The July court ruling calls for caution on
uncertified write-ins, without identifying winners division by division.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from openpyxl import load_workbook

COUNTY = Path(__file__).resolve().parents[2] / 'committee/philadelphia.json'
RESULTS = 'https://vote.phila.gov/media/2026_Primary_Committeepeople_Results.xlsx'
SHA = '66bfb67cbc55a2e688f97d18372bd6f9e554701f69ddba0721c9e63155f67093'
RULING = 'https://billypenn.com/2026/07/20/write-in-candidates-election-lawsuit-philadelphia-commissioners-wolfe/'
CHECKED = '2026-12-01'


def write_in_votes(workbook):
    if hashlib.sha256(workbook.read_bytes()).hexdigest() != SHA:
        raise ValueError('Philadelphia workbook edition changed')
    rows = load_workbook(workbook, read_only=True, data_only=True).active.values
    if next(rows) != ('Race', 'PartyCode', 'Selection', 'Precinct', 'Votes'):
        raise ValueError('Unexpected precinct results columns')
    votes = {}
    for race, party, choice, district, count in rows:
        if party == 'REP' and choice == 'Write-in':
            if district in votes or not isinstance(count, int) or count < 0:
                raise ValueError(f'Unexpected Republican write-in line for {district}')
            votes[district] = count
    return votes


def reconcile(doc, votes):
    if set(votes) != {p['name'] for p in doc['precincts']} or len(votes) != 1703:
        raise ValueError('Philadelphia ward and division keys do not match')
    counts = Counter()
    roster_counts = Counter()
    roster_urls = {source['url'] for source in doc['sources'] if source['type'] == 'roster'}
    for precinct in doc['precincts']:
        seats = precinct['seats']
        if len(seats) != 2:
            raise ValueError(f'Unexpected Philadelphia seat allocation for {precinct["name"]}')
        if all(seat.get('source_url') in roster_urls for seat in seats):
            roster_counts.update(seat['status'] for seat in seats)
            continue
        gaps = [seat for seat in seats if seat['status'] == 'empty' or
                (seat['status'] == 'unknown' and seat.get('source_url') == RESULTS)]
        # Each vote can account for at most one unconfirmed seat. Keep June winners
        # intact and leave the separate, unresolved 42-06 tie intact.
        for i, seat in enumerate(gaps):
            if i < votes[precinct['name']]:
                seat.update(status='unknown', source_url=RESULTS, source_checked_at=CHECKED)
        counts.update(seat['status'] for seat in seats)
    expected = Counter(filled=304, empty=2465, unknown=637)
    # Ward 30 was subsequently verified by the local committee. Keep those
    # 34 later observations out of this historical June workbook check.
    if roster_counts:
        expected.subtract({'filled': 1, 'empty': 25, 'unknown': 8})
    if counts != expected:
        raise ValueError(f'Unexpected Philadelphia reconciliation: {counts}')
    counts.update(roster_counts)
    doc['totals'].update(counts)
    doc['checked_at'] = CHECKED
    next(s for s in doc['sources'] if s['url'] == RESULTS)['sha256'] = SHA
    if not any(s['url'] == RULING for s in doc['sources']):
        doc['sources'].append({'url': RULING, 'title': 'July court order reporting on four Philadelphia write-in candidates', 'type': 'source_directory', 'as_of': '2026-07-20'})
    note = (
        'Philadelphia uses ward-divisions with two Republican Ward Executive Committee seats each. '
        'The June City Commissioners winners list gives 304 winners across 1,703 divisions. The June list had '
        '3,101 gaps and one unresolved second-seat tie in 42-06. The July court order recognizing four further '
        'write-in winners was reported without a division-level list. The official division workbook was checked '
        'December 1, 2026. It shows Republican write-in votes in 430 divisions with June gaps. Up to one gap '
        'per recorded write-in vote is retained as unknown, yielding 636 additional unverified positions. '
        'Remaining gaps represent historical election evidence. Appointments and later certifications require '
        'a newer roster or an official division-level determination.'
    )
    if not doc['notes'].startswith(note):
        doc['notes'] = note
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    doc = json.loads(COUNTY.read_text())
    counts = reconcile(doc, write_in_votes(args.workbook))
    if args.write:
        COUNTY.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n')
    print('Philadelphia:', dict(counts))


if __name__ == '__main__':
    main()
