#!/usr/bin/env python3
"""Apply the reviewed Lancaster County GOP roster to the existing precincts."""

import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/lancaster.json'
CAPTURE = ROOT / 'tools/evidence/lancaster-pa-party-roster-2026-11-30.json'
CAPTURE_SHA256 = 'b3f53b2c3d47a52fc8026bbc561a1478d7ebaa7508eb88feb4b3ae53b8717c3b'
SOURCE = 'https://lancasterrepublicans.com/rclc-committee-members/'
SOURCE_API = 'https://lancasterrepublicans.com/wp-json/wp/v2/pages/6695?_fields=date,modified,modified_gmt,link,content'
AS_OF = '2026-11-30'
CHECKED_AT = '2026-12-01'


def main() -> None:
    capture = CAPTURE.read_bytes()
    if hashlib.sha256(capture).hexdigest() != CAPTURE_SHA256:
        raise ValueError('Lancaster roster capture differs from the reviewed extract')
    roster = json.loads(capture)
    county = json.loads(COUNTY.read_text())
    precincts = county['precincts']
    if len(precincts) != 240 or set(roster) != {p['name'] for p in precincts}:
        raise ValueError('Lancaster roster does not match the 240 existing precincts')
    counts = Counter()
    for precinct in precincts:
        rows = roster[precinct['name']]
        if len(precinct['seats']) != 2 or set(rows) != {s['seat'] for s in precinct['seats']}:
            raise ValueError(f"Seat mismatch in {precinct['name']}")
        # Both rows are explicit. Empty rows in the extract originated in the
        # literal VACANT labels on the county party page.
        precinct['seats'] = [
            {'seat': seat['seat'], **rows[seat['seat']], 'source_url': SOURCE,
             'source_checked_at': CHECKED_AT}
            for seat in precinct['seats']
        ]
        counts.update(seat['status'] for seat in precinct['seats'])
    if counts != {'filled': 325, 'empty': 155}:
        raise ValueError(f'Unexpected Lancaster counts: {counts}')

    county['checked_at'] = CHECKED_AT
    county['method'] = 'roster'
    county['as_of'] = AS_OF
    county['sources'] = [
        {'url': SOURCE, 'title': 'Republican Committee of Lancaster County member roster, page updated November 30, 2026',
         'type': 'roster', 'as_of': AS_OF},
        {'url': SOURCE_API, 'title': 'Public roster page and November 30 modification timestamp',
         'type': 'roster', 'as_of': AS_OF,
         'sha256': 'fefabf105b3dd272b728d4b2c70ccb52e37bc8d7f4f4b03cd3234357d32f1c7c'},
        *(source for source in county['sources'] if source['url'] not in {SOURCE, SOURCE_API}),
    ]
    county['totals'].update(filled=counts['filled'], empty=counts['empty'], empty_no_filer=0, unknown=0)
    county['notes'] = (
        'The Republican Committee of Lancaster County member roster, checked December 1, '
        'names 325 members and explicitly marks 155 seats VACANT in 240 precincts. '
        'November 30 is the page modification date shown in its public WordPress metadata. '
        'The 240 precinct labels were matched to the county primary inventory, and the '
        'roster order was checked against names in the election-derived data. The later '
        'party roster is the source for all seat statuses. The June 2 certified primary '
        'results are retained as historical evidence. Confirm any subsequent changes '
        'with the county party.'
    )
    COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    print('Lancaster: 240 precincts, 325 named filled, 155 explicitly vacant, 0 unknown')


if __name__ == '__main__':
    main()
