#!/usr/bin/env python3
"""Rebuild dated NY county-committee minimums from the archived NYS GIS snapshot.

The official election-district layer describes its geography as of June 12,
2025. New York Election Law §2-104 requires at least two county committee
members per election district, but a county party may authorize more. The
snapshot cannot establish the current 2026 district map, party allocation,
election results, occupants, or vacancies. Every generated county remains
partial and every listed seat remains unknown.

Usage from repository root:
  python3 -I war_map/tools/import-ny-gis-county-minimums.py
  python3 -I war_map/tools/import-ny-gis-county-minimums.py --write

The archived snapshot was downloaded from layer 4 of the NYS Elections
Districts and Polling Locations FeatureServer with fields OBJECTID, County,
Municipality, Election_District, sorted by OBJECTID in pages of 1000. To
refresh after another election, download a new official snapshot, review its
stated district vintage and county-specific evidence, and update the pinned
hash and county allowlist deliberately. Do not rerun --write on newer records.
"""

import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = Path(__file__).resolve().parent / 'snapshots/ny-ed-all-2025.json.gz'
SHA256 = '26c6c1a6c759a513f4c8062d7efb7b855f9c8e825556922b58fdb932ca45cc0a'
LAYER = ('https://services6.arcgis.com/EbVsqZ18sv1kVJ3k/ArcGIS/rest/services/'
         'NYS_Elections_Districts_and_Polling_Locations/FeatureServer/4')
LAW = 'https://www.nysenate.gov/legislation/laws/ELN/2-104'
VINTAGE = '2025-06-12'
CHECKED = '2026-11-28'
COUNTIES = (
    'allegany broome cayuga chemung chenango clinton columbia delaware dutchess '
    'essex franklin fulton greene herkimer jefferson lewis livingston nassau '
    'new-york orange orleans oswego otsego putnam rensselaer richmond saratoga '
    'schenectady schoharie schuyler seneca st-lawrence steuben tompkins ulster '
    'warren washington wyoming'
).split()


def source_name(slug):
    if slug == 'new-york':
        return 'New York'
    if slug == 'st-lawrence':
        return 'St Lawrence'
    return slug.title()


def load_districts():
    raw = gzip.decompress(SNAPSHOT.read_bytes())
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError('Archived NYS GIS snapshot checksum changed')
    data = json.loads(raw)
    if data.get('as_of') != VINTAGE or len(data.get('features', [])) != 13335:
        raise ValueError('NYS GIS snapshot metadata or total changed')
    by_county = defaultdict(set)
    object_ids = set()
    for feature in data['features']:
        attrs = feature['attributes']
        if set(attrs) != {'OBJECTID', 'County', 'Municipality', 'Election_District'}:
            raise ValueError(f'Unexpected NYS GIS attributes: {attrs}')
        oid = attrs['OBJECTID']
        if oid in object_ids:
            raise ValueError(f'Duplicate NYS GIS OBJECTID: {oid}')
        object_ids.add(oid)
        if not all((attrs['County'], attrs['Municipality'], attrs['Election_District'])):
            raise ValueError(f'GIS district lacks county, municipality or label: {attrs}')
        # Some GIS districts have multiple polygon parts. Count each named
        # municipality/district once, rather than counting those geometries.
        by_county[attrs['County']].add((attrs['Municipality'], attrs['Election_District']))
    if len(by_county) != 62:
        raise ValueError('NYS GIS snapshot does not contain all 62 counties')
    return by_county


def expected_record(original, labels):
    district_count = len(labels)
    rows = [{'name': label, 'seats': [
        {'seat': 'Minimum member 1', 'status': 'unknown'},
        {'seat': 'Minimum member 2', 'status': 'unknown'},
    ]} for label in sorted(labels)]
    doc = dict(original)
    doc.update({
        'checked_at': CHECKED,
        'method': 'seat_allocation',
        'election': 'Dated GIS district minimum; current Republican committee cycle unverified',
        'as_of': VINTAGE,
        'seats_per_precinct': 2,
        'precincts': rows,
        'totals': {'precincts': district_count, 'seats': 2 * district_count,
                   'filled': 0, 'empty': 0, 'empty_no_filer': 0,
                   'unknown': 2 * district_count},
        'coverage': 'partial',
        'coverage_note': (f'Dated minimum: {district_count} unique GIS election districts as of '
                          'June 12, 2025, at least two GOP county committee positions each. '
                          'Additional seats, later district changes, outcomes and current '
                          'membership are unverified.'),
    })
    old_notes = doc['notes']
    corrections = (
        ('No seats are counted; all actual seats remain unverified.',
         'No complete current seat inventory is counted statewide; current allocation and occupants remain unverified.'),
        ('No official ED list was compiled, so precincts are empty.',
         'No current county-specific ED list was compiled; the dated NYS GIS minimum is now listed.'),
        ('No official list of election districts could be retrieved (the NYS BOE enrollment-by-ED files sit behind a Cloudflare challenge), so precincts are empty.',
         'The NYS BOE enrollment-by-ED files were inaccessible; the dated NYS GIS minimum is now listed.'),
        ('no official election-district list was available and precincts are empty.',
         'no current county-specific election-district list was available; the dated NYS GIS minimum is now listed.'),
        ('No official ED list was retrieved (NYS BOE sites are behind a Cloudflare challenge), so precincts are empty.',
         'No current county-specific ED list was retrieved; the dated NYS GIS minimum is now listed.'),
        ('no ED-level figures are published here.',
         'no complete party-specific ED allocation or occupancy is published here.'),
        ('With neither the filers nor the seats per ED public, the EDs are not listed and totals are zero; this is a lack of evidence, not a count of empty seats.',
         'The dated NYS GIS ED minimum is now listed; party-specific seat counts and occupancy remain unverified, with no vacancy inference.'),
        ('all actual seats remain unverified.',
         'all occupants and the complete current allocation remain unverified.'),
    )
    for stale, updated in corrections:
        old_notes = old_notes.replace(stale, updated)
    doc['notes'] = old_notes
    marker = (' The NYS election-district GIS layer describes its district data as of '
              'June 12, 2025. Duplicate polygon rows with the same municipality and '
              'district label are counted once. Election Law §2-104 requires at '
              'least two county committee members per district; the listed positions '
              'are a dated lower bound, not the complete current GOP party allocation. '
              'No certified winners, appointments or vacancies are inferred. This '
              'partial county is excluded from statewide seat totals.')
    if marker not in doc['notes']:
        doc['notes'] += marker
    doc['sources'] = [s for s in doc['sources'] if s['url'] not in {LAYER, LAW}] + [
        {'url': LAW,
         'title': 'New York Election Law §2-104: at least two county committee members per election district',
         'type': 'rules', 'as_of': CHECKED},
        {'url': LAYER,
         'title': 'NYS election-district GIS layer; district data described as of June 12, 2025',
         'type': 'seat_allocation', 'as_of': VINTAGE, 'sha256': SHA256},
    ]
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    by_county = load_districts()
    total_districts = 0
    for slug in COUNTIES:
        path = ROOT / 'states/ny/committee' / f'{slug}-county.json'
        original = json.loads(path.read_text())
        if original['county'] != source_name(slug).replace('St Lawrence', 'St. Lawrence') + ' County':
            raise ValueError(f'County file name does not match GIS county: {path}')
        existing = original['totals']['seats']
        if existing and (original.get('method') != 'seat_allocation' or
                         original.get('as_of') != VINTAGE):
            raise ValueError(f'{slug}: newer or separate evidence needs manual review')
        if original.get('coverage') != 'partial':
            raise ValueError(f'{slug}: refusing to overwrite complete county inventory')
        pairs = by_county[source_name(slug)]
        labels = {label for _, label in pairs}
        if not pairs or len(labels) != len(pairs):
            raise ValueError(f'{slug}: GIS district labels need disambiguation')
        expected = expected_record(original, labels)
        total_districts += len(labels)
        if args.write:
            path.write_text(json.dumps(expected, indent=2, ensure_ascii=False) + '\n')
        elif original != expected:
            raise ValueError(f'{slug}: stored county differs from pinned GIS snapshot; rerun --write after review')
    print(f'NY GIS minimum: {len(COUNTIES)} partial counties, {total_districts} '
          f'dated districts, at least {2 * total_districts} seats; all occupancy unknown')


if __name__ == '__main__':
    main()
