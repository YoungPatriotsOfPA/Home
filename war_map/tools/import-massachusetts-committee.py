#!/usr/bin/env python3
"""Build Massachusetts 2024–2028 Republican ward/town committee inventories.

Download the Republican/Democratic workbook linked from the Secretary of the
Commonwealth's ward/town committee guide, then run:

  python3 -I war_map/tools/import-massachusetts-committee.py WORKBOOK.xlsx
  python3 -I war_map/tools/import-massachusetts-committee.py WORKBOOK.xlsx --write

The workbook fixes the number elected at the 2024 presidential primary, not
who currently occupies a seat. Existing verified local roster counts are kept
only when their town and 35-seat capacity match the workbook exactly.
"""

import argparse
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
MA = ROOT / 'states/ma'
WORKBOOK_URL = 'https://www.sec.state.ma.us/divisions/elections/download/getting-on-the-ballot/2024-number-to-be-elected.xlsx'
WORKBOOK_SHA256 = '6527f4201134e1d24dd1eb9795c00430dd20f7f50e718eda896c3a09144a7c94'
GUIDE_URL = 'https://www.sec.state.ma.us/divisions/elections/getting-on-the-ballot/how-to-run-ward.htm'
TERM_URL = 'https://malegislature.gov/Laws/GeneralLaws/PartI/TitleVIII/Chapter52/Section2'
CAPACITY_URL = 'https://malegislature.gov/Laws/GeneralLaws/PartI/TitleVIII/Chapter52/Section9'
XMLNS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def workbook_rows(path):
    with ZipFile(path) as archive:
        book = ET.fromstring(archive.read('xl/workbook.xml'))
        sheets = [s.attrib['name'] for s in book.findall('.//m:sheets/m:sheet', XMLNS)]
        if sheets != ['Democratic', 'Republican']:
            raise ValueError(f'Unexpected workbook sheets: {sheets}')
        strings_xml = ET.fromstring(archive.read('xl/sharedStrings.xml'))
        strings = [''.join(x.itertext()) for x in strings_xml.findall('m:si', XMLNS)]
        sheet = ET.fromstring(archive.read('xl/worksheets/sheet2.xml'))
        raw = []
        for row in sheet.findall('.//m:sheetData/m:row', XMLNS):
            values = {}
            for cell in row.findall('m:c', XMLNS):
                ref = cell.attrib['r']; col = re.match(r'[A-Z]+', ref).group()
                v = cell.find('m:v', XMLNS)
                if v is not None:
                    values[col] = strings[int(v.text)] if cell.attrib.get('t') == 's' else v.text
            raw.append((values.get('A'), values.get('B'), values.get('C')))
    if raw[0] != ('City/Town', 'Ward', '2024 Number to be Elected'):
        raise ValueError(f'Unexpected Republican sheet header: {raw[0]}')
    rows = []
    for town, ward, count in raw[1:]:
        if town is None and ward is None and count is None:
            continue
        if not town or not count or (ward is not None and not re.fullmatch(r'[0-9]+|[A-F]', str(ward))):
            raise ValueError(f'Incomplete ward/town row: {(town, ward, count)}')
        count = int(count)
        if not 3 <= count <= 35:
            raise ValueError(f'Out-of-range capacity: {(town, ward, count)}')
        rows.append((town.strip(), str(ward) if ward is not None else None, count))
    if len(rows) != 600 or len({(t, w) for t, w, _ in rows}) != 600:
        raise ValueError(f'Expected 600 unique ward/town units, got {len(rows)}')
    if len({t for t, _, _ in rows}) != 351 or sum(n for _, _, n in rows) != 17659:
        raise ValueError('Expected 351 municipalities and 17,659 authorized positions')
    return rows


def county_lookup():
    counties = json.loads((MA / 'index.json').read_text())['counties']
    lookup = {}
    for county in counties:
        geo = json.loads((MA / f"{county['slug']}.json").read_text())
        for feature in geo['features']:
            town = re.split(r' (?:Ward|Precinct) ', feature['properties']['name'])[0]
            key = town.casefold()
            if key in lookup and lookup[key] != county['slug']:
                raise ValueError(f'{town} maps to multiple counties')
            lookup[key] = county['slug']
    if len(lookup) != 351:
        raise ValueError(f'Expected 351 normalized map municipality labels, got {len(lookup)}')
    lookup['manchester'] = lookup['manchester-by-the-sea']
    return counties, lookup


def existing_roster(slug, unit, capacity):
    path = MA / 'committee' / f'{slug}.json'
    if not path.exists():
        return 0, [], None
    old = json.loads(path.read_text())
    for prior in old['precincts']:
        town = prior['name'].split(' Republican Town Committee')[0]
        if town != unit:
            continue
        statuses = [s['status'] for s in prior['seats']]
        if len(statuses) != capacity or any(s not in ('filled', 'unknown') for s in statuses):
            raise ValueError(f'Existing {unit} roster does not reconcile with workbook capacity')
        if any('holder' in s for s in prior['seats']):
            raise ValueError(f'Unexpected holder name in {unit} file')
        local = [s for s in old['sources'] if s.get('type') in ('roster', 'results')]
        if statuses.count('filled') and not local:
            raise ValueError(f'Existing {unit} filled seats lack a roster or results source')
        return statuses.count('filled'), local, old['as_of']
    return 0, [], None


def build(path, checked_at):
    rows = workbook_rows(path)
    counties, lookup = county_lookup()
    by_county = defaultdict(list)
    for town, ward, capacity in rows:
        slug = lookup.get(town.casefold())
        if not slug:
            raise ValueError(f'No county mapping for {town}')
        by_county[slug].append((town, ward, capacity))
    if len(by_county) != 14:
        raise ValueError(f'Expected all 14 counties, got {len(by_county)}')
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != WORKBOOK_SHA256:
        raise ValueError(f'Unexpected workbook SHA-256: {sha}')
    docs = {}
    for county in counties:
        slug = county['slug']
        units = []
        local_sources = []
        latest_roster_date = None
        filled_total = 0
        for town, ward, capacity in by_county[slug]:
            label = f'{town} Ward {ward}' if ward else f'{town} Republican Town Committee'
            verified, sources, as_of = (existing_roster(slug, town, capacity) if ward is None else (0, [], None))
            if verified:
                filled_total += verified
                latest_roster_date = max(latest_roster_date or as_of, as_of)
            for source in sources:
                if source['url'] not in {s['url'] for s in local_sources}:
                    local_sources.append(source)
            units.append({'name': label, 'seats': [
                {'seat': f'Member {n}', 'status': 'filled' if n <= verified else 'unknown'}
                for n in range(1, capacity + 1)]})
        count = sum(len(unit['seats']) for unit in units)
        doc = {
            'county': county['name'], 'checked_at': checked_at,
            'method': 'seat_allocation',
            'election': 'March 5, 2024 Presidential Primary; 2024–2028 ward/town committee term',
            'as_of': latest_roster_date or '2024-03-05', 'seats_per_precinct': None,
            'sources': [{
                'url': WORKBOOK_URL,
                'title': 'Massachusetts Secretary of the Commonwealth, Republican ward/town committee number to be elected in 2024',
                'type': 'rules', 'as_of': '2024-03-05', 'sha256': sha,
            }, {
                'url': GUIDE_URL,
                'title': 'Secretary of the Commonwealth guide: certified ward/town results are sent to local clerks and state party, not collected by Elections Division',
                'type': 'source_directory', 'as_of': '2024-03-05',
            }, {
                'url': TERM_URL,
                'title': 'Massachusetts General Laws c.52 §2: ward/town committee elected at presidential primary for four-year term',
                'type': 'rules', 'as_of': checked_at,
            }, {
                'url': CAPACITY_URL,
                'title': 'Massachusetts General Laws c.52 §9: ward/town committee fixes 3–35 elected positions for presidential primary',
                'type': 'rules', 'as_of': checked_at,
            }, *local_sources],
            'precincts': units,
            'totals': {'precincts': len(units), 'seats': count, 'filled': filled_total,
                       'empty': 0, 'empty_no_filer': 0, 'unknown': count - filled_total},
            'coverage': 'full',
            'coverage_note': 'All 2024 election ward/town committee position capacities are listed; current occupancy is unverified except separately sourced local roster members.',
            'notes': ('The official 2024 Republican worksheet enumerates all ward/town committee positions for the four-year term. '
                      'This is a complete authorized election-capacity inventory, not a current membership roster. '
                      'The Secretary of the Commonwealth does not collect the local certified results; local clerks and the state party receive them. '
                      'Vacancies can be filled after election. Existing verified local roster counts were retained only for matching town units; '
                      'all other seats are unknown, including units with fewer filed candidates than positions. '
                      'County assignment is checked against the map municipality labels; map precinct polygons are not committee seats.'),
        }
        docs[slug] = doc
    if sum(d['totals']['seats'] for d in docs.values()) != 17659:
        raise ValueError('County totals do not balance to workbook')
    return docs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    checked_at = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    docs = build(args.workbook, checked_at)
    print(json.dumps({slug: d['totals'] for slug, d in docs.items()}, indent=1))
    if args.write:
        folder = MA / 'committee'
        folder.mkdir(exist_ok=True)
        for slug, doc in docs.items():
            (folder / f'{slug}.json').write_text(json.dumps(doc, indent=1) + '\n')


if __name__ == '__main__':
    main()
