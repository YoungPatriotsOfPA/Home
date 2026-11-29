#!/usr/bin/env python3
"""Check TN SEC county entries against a dated 33-district official snapshot.

The snapshot in tools/evidence transcribes county labels from the Tennessee
General Assembly's Senate member pages. Review a new map edition and update
that snapshot before refreshing post-redistricting entries. This verifies
geography and duplicate records, not a county party's complete CEC capacity.
"""

import json
import re
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = Path(__file__).resolve().parent / 'evidence/tn-2026-senate-district-counties.json'
COUNTIES = ROOT / 'states/tn/committee'


def county_names(raw):
    text = re.sub(r'\bCount(?:y|ies)\b', '', raw, flags=re.I)
    return [re.sub(r'^(?:and\s+)?(?:part of\s+)?', '', name.strip(), flags=re.I)
            for name in re.split(r',|\band\b', text) if name.strip()]


def main():
    snapshot = json.loads(SNAPSHOT.read_text())
    districts = snapshot['districts']
    assert [item['district'] for item in districts] == list(range(1, 34))
    by_county = defaultdict(set)
    for item in districts:
        assert item['source_url'].startswith('https://wapp.capitol.tn.gov/')
        for name in county_names(item['raw_geography']):
            by_county[name].add(item['district'])
    files = sorted(COUNTIES.glob('*-county.json'))
    file_counties = {json.loads(path.read_text())['county'].removesuffix(' County') for path in files}
    assert len(files) == 95 and set(by_county) == file_counties, (len(files), set(by_county) ^ file_counties)
    checked = 0
    for path in files:
        data = json.loads(path.read_text())
        county = data['county'].removesuffix(' County')
        names_seen = set()
        for precinct in data.get('precincts', []):
            match = re.fullmatch(r'State Executive Committee representatives for District (\d+)', precinct['name'])
            if not match:
                continue
            district = int(match.group(1))
            if by_county[county] != {district}:
                raise ValueError(f'{county}: district {district} is not a unique whole-county assignment: {sorted(by_county[county])}')
            assert len(precinct['seats']) == 2, path
            for seat in precinct['seats']:
                name = seat.get('holder')
                assert seat['status'] == 'filled' and name, (path, seat)
                if name in names_seen:
                    raise ValueError(f'{county}: duplicate SEC name {name}')
                names_seen.add(name)
                assert seat['source_url'] == 'https://tngop.org/state-executive-committee'
                assert seat['source_checked_at'] == snapshot['checked_at']
            checked += 1
    print(f'{len(districts)} official district lists; {len(by_county)} counties; {checked} unique whole-county SEC entries checked')


if __name__ == '__main__':
    main()
