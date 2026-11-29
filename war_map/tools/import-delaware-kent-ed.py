#!/usr/bin/env python3
"""Build Kent GOP's minimum election-district committee inventory.

The official 2026 Kent polling-place list is the district source. Its 31-16
federal voting district is excluded because the county bylaws require an
ordinary resident election-district committee. This is a lower bound, not a
complete membership or vacancy roster.
"""

from collections import Counter
from datetime import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/de/committee/kent-county.json'
POLL_URL = 'https://elections.delaware.gov/elections/votinglocations_kent_general.html'
PARTY_URL = 'https://www.kentrepublicans.com/bylaws'
LEADERS_URL = 'https://www.kentrepublicans.com/representative-districts'
LEADERS = {
    '11': [('Chair', 'John Foltz'), ('Vice Chair', 'Robert Close'), ('Secretary', 'Nancy Pettit'), ('Treasurer', 'Jim Melville'), ('PIO', 'John Nichols')],
    '28': [('Chair', 'Charlotte Middleton-Johnson'), ('Vice Chair', 'Robert Johnson'), ('Secretary', 'Dorothy James-Seeney'), ('Treasurer', 'Jerry Debock')],
    '29': [('Chair', 'John Burris'), ('Secretary', 'Jane Welch'), ('Treasurer', 'Rocke Gaston'), ('Information Officer', 'Dave Skocik')],
    '30': [('Chair', 'Lee Dean'), ('Vice Chair', 'Randy Wood'), ('Secretary', 'Gerlinde Lancellotti'), ('Treasurer', 'Kathy Blanchette'), ('PIO', 'Ben Cassell')],
    '31': [('Chair', 'John Davis'), ('Vice Chair', 'Joe Vilani'), ('Secretary', 'Patty Vilani'), ('Treasurer', 'David Anderson')],
    '32': [('Chair', 'Amber Kennedy'), ('Vice Chair/Secretary', 'Steven Kennedy'), ('Treasurer', 'Tim Pancoast'), ('PIO', 'Kim Petters')],
    '33': [('Chair', 'Charlie Parker'), ('Vice Chair', 'Denis Willey'), ('Secretary', 'Avery Fenrow'), ('Treasurer', 'Joe Micucci')],
    '34': [('Chair', 'Patricia "Trish" Rodriguez'), ('Vice Chair', 'Ron Poliquin'), ('Secretary', 'Suzanne Barr'), ('Treasurer', 'Bob Dworkowski')],
}
EXPECTED = {'11': 10, '28': 13, '29': 12, '30': 17,
            '31': 10, '32': 12, '33': 12, '34': 11}
DISTRICTS = {
    '11': range(5, 15),
    '28': range(2, 15),
    '29': range(1, 13),
    '30': range(1, 18),
    '31': range(1, 11),
    '32': range(1, 13),
    '33': range(1, 13),
    '34': range(1, 12),
}


def build():
    doc = json.loads(COUNTY.read_text())
    if doc.get('minimum_ed_source') != POLL_URL:
        leaders = doc['precincts']
        if len(leaders) != 8 or sum(len(unit['seats']) for unit in leaders) != 15:
            raise ValueError('Expected eight existing representative districts and 15 listed leadership roles')
        doc['district_leadership'] = [
            {'district': unit['name'], 'roles': [seat['seat'] for seat in unit['seats']]}
            for unit in leaders
        ]
    ids = [f'{rd}-{ed:02d}' for rd, numbers in DISTRICTS.items() for ed in numbers]
    if len(ids) != 97 or len(set(ids)) != 97 or Counter(x[:2] for x in ids) != EXPECTED:
        raise ValueError('Kent 2026 ordinary election district inventory changed')
    doc['precincts'] = [
        {'name': f'Election District {district}', 'seats': [
            {'seat': f'Minimum committee position {n}', 'status': 'unknown'}
            for n in range(1, 4)]}
        for district in ids
    ]
    doc['method'] = 'seat_allocation'
    doc['checked_at'] = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    doc['as_of'] = doc['checked_at']
    doc['seats_per_precinct'] = 3
    doc['minimum_ed_source'] = POLL_URL
    doc['district_leadership'] = [
        {'district': f'Representative District {rd}',
         'officers': [{'role': role, 'name': name} for role, name in officers],
         'source_url': LEADERS_URL, 'checked_at': doc['checked_at']}
        for rd, officers in LEADERS.items()
    ]
    # Expose these separately from ED seat totals in the state map. A district
    # officer may also be an ED member, so adding the roles as seats would
    # double-count people and falsely imply a complete roster.
    doc['verified_leadership'] = [
        {'role': f'Representative District {rd} {role}', 'name': name,
         'source_url': LEADERS_URL, 'checked_at': doc['checked_at']}
        for rd, officers in LEADERS.items() for role, name in officers
    ]
    if len(doc['verified_leadership']) != 34:
        raise ValueError('Kent representative-district leadership inventory changed')
    doc['sources'] = [s for s in doc['sources'] if s['url'] != POLL_URL] + [{
        'url': POLL_URL,
        'title': 'Delaware Department of Elections, Kent County polling places for 2026 general election: 97 ordinary election districts and federal voting district 31-16',
        'type': 'district_allocation', 'as_of': doc['checked_at'],
    }]
    if not any(s['url'] == PARTY_URL and s['type'] == 'rules' for s in doc['sources']):
        raise ValueError('Kent GOP bylaw source missing')
    doc['totals'] = {'precincts': 97, 'seats': 291, 'filled': 0,
                     'empty': 0, 'empty_no_filer': 0, 'unknown': 291}
    doc['coverage'] = 'partial'
    doc['coverage_note'] = (
        'Kent GOP bylaws require at least three members per election district committee and set no maximum. '
        'The state 2026 polling list identifies 97 ordinary Kent election districts, establishing at least 291 committee positions; all occupancy is unknown. '
        'The separately labeled federal voting district 31-16 is excluded. Thirty-four named representative-district leadership roles are retained as context, '
        'not added to this minimum because their holders may also be election-district members. Full capacity, distinct-member count, and vacancies are unverified.'
    )
    doc['notes'] = (
        'The 2026 general-election polling list was checked November 28, 2026. '
        'Thirty-four named representative-district officers are recorded in district_leadership from the county party roster, checked November 28, 2026, without adding them to the 291-position lower bound. '
        'The 32nd district has one combined Vice Chair/Secretary role. The 29th lists no vice chair; absence is not treated as a vacancy. '
        'Article I permits committee members from the same representative district to serve in an election district, so the position count must not be read as a unique-person count.'
    )
    return doc


if __name__ == '__main__':
    COUNTY.write_text(json.dumps(build(), indent=2) + '\n')
    print('Kent DE: 97 ordinary EDs x minimum 3 positions = 291; occupancy unknown')
