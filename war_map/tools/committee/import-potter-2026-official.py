#!/usr/bin/env python3
"""Apply the reviewed Potter County 2026 official committee-contest extract.

The source PDF is linked in the evidence JSON. Its server currently blocks
direct automated downloads, so review any replacement PDF before changing the
extract. Run without --write to validate and preview the classifications.
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/potter.json'
EVIDENCE = ROOT / 'tools/evidence/potter-pa-2026-official-committee-contests.json'


def source_label(name):
    name = name.replace('Oswayo Borough', 'Oswayo Boro')
    name = name.replace('Oswayo Township', 'Oswayo Twp')
    name = name.replace('Ulysses Borough', 'Ulysses Boro')
    name = name.replace('Ulysses Township', 'Ulysses Twp')
    name = name.replace(' Borough Ward ', ' Ward')
    name = re.sub(r' (Township|Borough)$', '', name)
    return name


def classify(contest):
    ballot = contest['ballot']
    write_ins = contest['write_in_votes']
    if not isinstance(write_ins, int) or write_ins < 0 or len(ballot) > 1:
        raise ValueError(f'Unexpected contest structure: {contest["contest"]}')
    if ballot:
        candidate = ballot[0]
        if not candidate['name'] or not isinstance(candidate['votes'], int):
            raise ValueError(f'Invalid ballot candidate: {contest["contest"]}')
        if candidate['votes'] > write_ins:
            return 'filled', candidate['name']
    if not ballot and write_ins == 0:
        return 'empty', None
    return 'unknown', None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    evidence = json.loads(EVIDENCE.read_text())
    county = json.loads(COUNTY.read_text())
    url = evidence['source_url']
    if evidence['checked_at'] != '2026-11-28':
        raise ValueError('Review a newer evidence extract before importing')
    source = next((s for s in county['sources'] if s['url'] == url), None)
    if source is None or source['as_of'] != '2026-06-03':
        raise ValueError('County source URL or report date changed')
    contests = {row['contest']: row for row in evidence['contests']}
    if len(contests) != 64 or len(county['precincts']) != 32:
        raise ValueError('Expected 64 distinct contests across 32 precincts')
    expected = set()
    counts = {'filled': 0, 'empty': 0, 'unknown': 0}
    for precinct in county['precincts']:
        if len(precinct['seats']) != 2:
            raise ValueError(f'Expected two seats in {precinct["name"]}')
        for seat in precinct['seats']:
            if seat['seat'] not in ('Committeeman', 'Committeewoman'):
                raise ValueError(f'Unexpected seat in {precinct["name"]}')
            label = f'Republican {seat["seat"]}- {source_label(precinct["name"])}'
            expected.add(label)
            status, holder = classify(contests[label])
            if seat['status'] not in ('unknown', status):
                raise ValueError(f'Review existing nonmatching status: {label}')
            seat['status'] = status
            seat.pop('holder', None)
            seat.pop('source_url', None)
            seat.pop('source_checked_at', None)
            if holder:
                seat['holder'] = holder
            if status != 'unknown':
                seat['source_url'] = url
                seat['source_checked_at'] = evidence['checked_at']
            counts[status] += 1
    if set(contests) != expected or counts != {'filled': 5, 'empty': 3, 'unknown': 56}:
        raise ValueError(f'Contest labels or conservative outcome counts changed: {counts}')
    county['method'] = 'election_results'
    county['totals'].update(counts)
    source['title'] = 'Potter County official May 19, 2026 primary summary, generated June 3; all 64 Republican committee contests reviewed from indexed PDF text'
    county['notes'] = (
        'The official May 19, 2026 Potter County primary summary reports one Republican '
        'Committeeman and one Committeewoman contest in each of 32 precincts. A reviewed '
        'extract of all 64 contests is saved in war_map/tools/evidence. Five ballot candidates '
        'received more votes than all write-ins combined and are counted filled at the election '
        'date. Pleasant Valley Committeeman and Committeewoman and Portage Committeewoman had '
        'no ballot candidate and zero write-ins; those three are empty at the election date. '
        'All 56 other contests had write-ins without a verified qualified winner and remain '
        'unknown. The county PDF was indexed publicly but its server returned 404 or 403 to direct '
        'requests during the November 28, 2026 check; later appointments, declines, and current '
        'occupancy remain unverified. The 2024 result is superseded for seat status.'
    )
    print(f'Potter: 64 seats, {counts["filled"]} filled, {counts["empty"]} empty at election, {counts["unknown"]} unknown')
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=2) + '\n')
        print(f'Updated {COUNTY}')


if __name__ == '__main__':
    main()
