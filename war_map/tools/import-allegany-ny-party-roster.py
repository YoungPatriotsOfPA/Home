#!/usr/bin/env python3
"""Refresh Allegany NY's party roster against its published district map.

Download https://www.alleganycogop.com/officers-committees to an HTML file,
review the page, then run with --html FILE. Add --write after inspecting the
preview. A changed roster digest requires a new manual source review.
"""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / 'states/ny/committee/allegany-county.json'
URL = 'https://www.alleganycogop.com/officers-committees'
MAP_URL = 'https://www.alleganyco.gov/wp-content/uploads/2024ElectionDistricts.pdf'
POLL_URL = 'https://www.alleganyco.gov/wp-content/uploads/2026-Poll-Site-Locations.pdf'
ROSTER_DIGEST = 'f409522fbe959507c652de1edc3b375c6d1aed56b64b384e55fde0b197a2c28e'


class TextNodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.nodes = []

    def handle_data(self, value):
        value = ' '.join(value.replace('\u200b', '').replace('\ufeff', '').split())
        if value:
            self.nodes.append(value)


def read_roster(path):
    parser = TextNodes()
    parser.feed(path.read_text())
    rows = []
    for value in parser.nodes:
        match = re.fullmatch(r'(.+?)-\s*([A-Za-z][A-Za-z 0-9]+)', value)
        if match:
            rows.append((match.group(1).strip(), match.group(2).strip()))
    digest = hashlib.sha256('\n'.join('|'.join(row) for row in rows).encode()).hexdigest()
    if len(rows) != 76 or digest != ROSTER_DIGEST:
        raise ValueError(f'Roster changed or was not extracted completely: {len(rows)} rows, SHA-256 {digest}')
    return rows


def district_label(name, bases):
    if name.endswith(' 1') and bases[name[:-2]] == 1:
        return name[:-2]
    return name


def update(county, rows, checked_at):
    names = defaultdict(list)
    district_chairs = 0
    for holder, district in rows:
        if district == 'District Chair':
            district_chairs += 1
            continue
        if district == 'Candeadea':  # party page spelling of Caneadea
            district = 'Caneadea'
        names[district].append(holder)
    if district_chairs != 5 or len(county['precincts']) not in (38, 39):
        raise ValueError('Party chair count or district inventory changed')
    if not any(p['name'] == 'Caneadea 2' for p in county['precincts']):
        county['precincts'].append({
            'name': 'Caneadea 2',
            'seats': [
                {'seat': 'Minimum member 1', 'status': 'unknown'},
                {'seat': 'Minimum member 2', 'status': 'unknown'},
            ],
        })
    county['precincts'].sort(key=lambda p: p['name'])
    bases = Counter(p['name'].rsplit(' ', 1)[0] for p in county['precincts']
                    if p['name'].rsplit(' ', 1)[-1].isdigit())
    used = set()
    filled = 0
    for precinct in county['precincts']:
        label = district_label(precinct['name'], bases)
        occupants = names.get(label, [])
        if len(occupants) > 2 or len(precinct['seats']) != 2:
            raise ValueError(f'Unexpected member count for {label}')
        used.add(label)
        for seat in precinct['seats']:
            if seat.get('source_url') not in (None, URL):
                raise ValueError(f'Other evidence for {label} needs review')
            seat['status'] = 'unknown'
            seat.pop('holder', None)
            seat.pop('source_url', None)
            seat.pop('source_checked_at', None)
        for seat, holder in zip(precinct['seats'], occupants):
            seat.update(status='filled', holder=holder, source_url=URL, source_checked_at=checked_at)
            filled += 1
    if (set(names) - used != {'Alfred 3', 'Caneadea'}
            or names['Alfred 3'] != ['Matthew Snyder']
            or len(names['Caneadea']) != 2 or filled != 68):
        raise ValueError(f'Unexpected unmatched party labels or member count: {set(names) - used}, {filled}')
    county['checked_at'] = checked_at
    county['method'] = 'roster'
    county['as_of'] = checked_at
    county['election'] = 'County GOP district roster observed November 28, 2026; publication date unstated'
    county['totals'].update(precincts=39, seats=78, filled=68, unknown=10)
    county['coverage_note'] = (
        'Sixty-eight named party-listed members match districts on the BOE 2024 map. The BOE 2026 '
        'polling notice adds Caneadea 2, but two party-listed Caneadea members are not assigned to '
        'District 1 or 2. The party page also lists Alfred 3, absent from the BOE 2024 map and 2026 '
        'polling notice. Ten of 78 minimum positions remain unknown; party-authorized extra seats '
        'remain unverified. This is a partial inventory, not a vacancy count.'
    )
    county['notes'] = (
        'The Allegany County GOP live Committees By District page, observed November 28, 2026, '
        'names 68 people matched to the BOE 2024 district map. The BOE 2026 poll-site notice explicitly '
        'lists Caneadea Districts 1 and 2, superseding the older one-district Caneadea map. The '
        'party page names David Pullen and Nancy Jo Pullen for Caneadea without a district number; '
        'they are not assigned to either precinct seat. One party spelling is Candeadea. The party '
        'page is undated and labels an additional Alfred 3 member, Matthew Snyder, although the '
        '2026 county notice says Alfred Districts 1 and 2 only; that name is unassigned. The page '
        'lists five district chairs separately, not counted as precinct seats without district '
        'assignments. Ten of 78 current known minimum positions remain occupancy-unknown. New York '
        'Election Law §2-104 permits extra party seats, and no current party-specific maximum '
        'or complete current district list was verified; county coverage remains partial. '
        'The named roster is a page observation, not a dated election certification or a '
        'guarantee against later changes.'
    )
    roster_source = next((s for s in county['sources'] if s['url'] == URL), None)
    if roster_source is None:
        roster_source = {
            'url': URL,
            'type': 'roster',
        }
        county['sources'].append(roster_source)
    roster_source.update({
        'title': 'Allegany County GOP Committees By District live roster: 68 members mapped, two Caneadea and one Alfred 3 name unassigned; normalized roster SHA-256 pinned in importer',
        'type': 'roster',
        'as_of': checked_at,
        'sha256': ROSTER_DIGEST,
    })
    if not any(s['url'] == MAP_URL for s in county['sources']):
        county['sources'].append({
            'url': MAP_URL,
            'title': 'Allegany County BOE election-district map, produced February 9, 2024: 38 labeled districts, Alfred 1 and 2 only',
            'type': 'district_allocation',
            'as_of': '2024-02-09',
        })
    if not any(s['url'] == POLL_URL for s in county['sources']):
        county['sources'].append({
            'url': POLL_URL,
            'title': 'Allegany County BOE November 2026 poll-site notice: Caneadea Districts 1 and 2; Alfred Districts 1 and 2',
            'type': 'election_districts',
            'as_of': '2026-11-03',
        })
    return filled


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--html', type=Path, required=True)
    parser.add_argument('--checked-at', default=date.today().isoformat())
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    checked_at = date.fromisoformat(args.checked_at).isoformat()
    county = json.loads(COUNTY.read_text())
    filled = update(county, read_roster(args.html), checked_at)
    print(f'Allegany NY: {filled} matched named members; Caneadea 1/2 and Alfred 3 unresolved; county remains partial')
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=2) + '\n')
        print(f'Updated {COUNTY}')


if __name__ == '__main__':
    main()
