#!/usr/bin/env python3
"""Apply the reviewed Franklin County GOP's public 11-page roster capture.

The source page is undated and paginated by a dynamic widget. Its 146 public
committee cards were captured on 2026-11-28 without contact details and saved
as a pinned JSON extract. Review a fresh edition before changing the digest.
"""

import collections
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee' / 'franklin.json'
EVIDENCE = ROOT / 'tools' / 'evidence' / 'franklin-pa-party-roster-2026-11-28.json'
EVIDENCE_SHA256 = 'ccb8dbf8612c00976f017047e862a48466e520a9fb03d8c1a86796caef29f0cc'
SOURCE_URL = 'https://www.franklincountyrepublicans.org/about-fcrc'
CHECKED_AT = '2026-11-28'


def main() -> None:
    digest = hashlib.sha256(EVIDENCE.read_bytes()).hexdigest()
    if digest != EVIDENCE_SHA256:
        raise ValueError(f'Franklin roster capture changed: {digest}')
    capture = json.loads(EVIDENCE.read_text())
    assert capture['source_url'] == SOURCE_URL and capture['checked_at'] == CHECKED_AT
    rows = capture['rows']
    assert len(rows) == 146
    assert {row['page'] for row in rows} == set(range(1, 12))
    assert sum(row['display'] == 'OPEN' for row in rows) == 91
    by_precinct = collections.defaultdict(list)
    for row in rows:
        assert row['display'].strip()
        by_precinct[row['precinct']].append(row)

    county = json.loads(COUNTY.read_text())
    precincts = {precinct['name']: precinct for precinct in county['precincts']}
    assert len(precincts) == 73 and set(by_precinct) == set(precincts)
    assert all(len(group) == 2 for group in by_precinct.values())
    assert county['totals']['seats'] == 146

    for name, precinct in precincts.items():
        seats = precinct['seats']
        assert len(seats) == 2
        # These two generic slots have no sex or numbered identity in the
        # party directory. Keep named members first so an older ballot-winner
        # observation is not spuriously shifted into an OPEN slot.
        named = [row for row in by_precinct[name] if row['display'] != 'OPEN']
        open_rows = [row for row in by_precinct[name] if row['display'] == 'OPEN']
        assert sum(seat['status'] == 'filled' for seat in seats) <= len(named), name
        assert sum(seat['status'] == 'empty' for seat in seats) <= len(open_rows), name
        for seat, row in zip(seats, named + open_rows):
            seat['status'] = 'empty' if row['display'] == 'OPEN' else 'filled'
            seat.pop('holder', None)
            if row['display'] != 'OPEN':
                seat['holder'] = row['display']
            seat['source_url'] = SOURCE_URL
            seat['source_checked_at'] = CHECKED_AT

    county['checked_at'] = CHECKED_AT
    county['method'] = 'roster'
    county['as_of'] = CHECKED_AT
    if not any(source['url'] == SOURCE_URL for source in county['sources']):
        county['sources'].append({
            'url': SOURCE_URL,
            'title': 'Franklin County Republican Committee live Committeepersons directory, 11 pages and 146 cards; undated page checked November 28, 2026 (reviewed extract SHA-256 pinned in importer)',
            'type': 'roster',
            'as_of': CHECKED_AT,
            'sha256': EVIDENCE_SHA256,
        })
    county['notes'] = (
        'Franklin County Republicans allocate two generic Committeeperson seats '
        'in each of 73 precincts. The county party\'s undated live Committeepersons '
        'directory, checked November 28, 2026, lists all 146 positions: 55 named '
        'occupants and 91 explicitly marked OPEN. These are party-roster '
        'observations at the check date, not certified May 2026 election results; '
        'later changes remain unverified. The 11-page public directory was '
        'captured without contact details and pinned by checksum in the importer. '
        'The two positions within each precinct are not distinguished by the '
        'directory, so member names are assigned to generic slots in display '
        'order with named positions first. The county\'s separately cited May 2026 '
        'primary results remain historical evidence; their reported write-in '
        'totals do not establish accepted winners or override this dated roster.'
    )
    totals = county['totals']
    for status in ('filled', 'empty', 'empty_no_filer', 'unknown'):
        totals[status] = sum(
            seat['status'] == status
            for precinct in county['precincts'] for seat in precinct['seats']
        )
    assert (totals['filled'], totals['empty'], totals['empty_no_filer'], totals['unknown']) == (55, 91, 0, 0)
    COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    print('Franklin: 73 precincts, 55 named filled, 91 explicitly open, 0 unknown')


if __name__ == '__main__':
    main()
