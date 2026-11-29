#!/usr/bin/env python3
"""Build Wisconsin county party district capacity from official 2026 sources.

Usage:
  python3 -I war_map/tools/build-wisconsin-statutory-districts.py \
    --mcd /path/Final_Ests_MCD_2026.xlsx \
    --january /path/january-wards.json --july /path/july-wards.json
  Add --write to create missing eligible county inventories. Existing files are
  never replaced. A county is eligible only when none of its municipalities
  crosses county lines, its exact municipality set appears in both LTSB ward
  snapshots, and each municipality is either at most 7,500 people or a larger
  city with a stable, complete aldermanic district set. All occupancy is unknown.
  Add --write-partial to create or verify lower-bound inventories for counties
  with unresolved municipalities. Only units wholly within the county and
  stable in both 2026 snapshots are included. Existing other county records
  are never replaced. Pinned, manually reviewed supplements add two unknown
  Two Rivers lower-bound polling-place units in Manitowoc and one unknown lower-bound
  Sheboygan town unit, and City of Ashland Districts 2–7 wholly inside Ashland
  County. River Falls' four city aldermanic districts are assigned to Pierce
  (Districts 2–4) and St. Croix (District 1) from the city's adopted ward
  resolution and current election page. Shared City of Ashland District 1
  remains outside both county counts until its member's county of residence is
  documented. Separately sourced party officers do not change district seats.
  Add --refresh-footnotes to reconcile existing generated partial inventories
  with the verified DOA workbook footnote markers. This only adds previously
  omitted districts and leaves every occupant unknown.

The ward JSON files are arrays of `attributes` objects from the official LTSB
FeatureServer layer 0 query with CNTY_NAME, MCD_NAME, CTV, and ALDERID fields. The
January and July layer URLs are recorded below and in every generated file.
"""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MCD_URL = 'https://doa.wi.gov/DIR/Final_Ests_MCD_2026.xlsx'
MCD_SHA = '9ca8d6282e927708f5018412422729f465fb3d7d69ea9da45cc88ae725b5cbac'
JAN_URL = 'https://services1.arcgis.com/FDsAtKBk8Hy4cAH0/ArcGIS/rest/services/WI_Municipal_Wards_January/FeatureServer/0'
JUL_URL = 'https://services1.arcgis.com/FDsAtKBk8Hy4cAH0/ArcGIS/rest/services/WI_Municipal_Wards_July/FeatureServer/0'
JAN_SHA = '0945f71f4c23839c18064a72bb370f8115fe9f51f5707f76fea6ce5010ab6395'
JUL_SHA = 'b5d7826cf5bb8e83545c6d3d4c90d2b135dc0441f9d2ebcfaff06048caae3128'
# Re-exported from the same official layers on 2026-11-28. These content pins
# ignore JSON whitespace, field order, and feature order, while retaining every
# county, municipality, type, and aldermanic-district value and duplicate row.
JAN_CONTENT_SHA = '352a3832451bbbd5fb2c35e85d11021a29e9ec13ef1622a42f63f62fb55ff9aa'
JUL_CONTENT_SHA = 'd423a1982e7f42812ab6284cec2a46f0d8775023de78f71b267dd47e74d1538e'
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
LABEL = {'T': 'Town', 'V': 'Village', 'C': 'City'}
FOOTNOTED_MCD_NAMES = {
    'Verona2', 'Fitchburg3', 'Madison3', 'Chester4', 'Marshfield5',
    'Mount Calvary5', 'Lisbon7', 'New Lisbon7', 'Franklin8',
    'Plymouth9', 'Footville9', 'Reedsburg10', 'Greenbush11', 'Mitchell11',
}
SHEBOYGAN_TOWN_CENSUS_URL = 'https://www.census.gov/quickfacts/fact/table/sheboygantownsheboygancountywisconsin/RHI325224'
SHEBOYGAN_TOWN_POLL_URL = ('https://cms5.revize.com/revize/sheboyganwi/'
                           'Notice%20of%20Location%20and%20Hours%20of%20Polling%20Place%20Spring%20Election%204.1.2025.pdf')
SHEBOYGAN_COUNTY_RESULT_URL = 'https://www.sheboygancounty.com/home/showpublisheddocument/20818/639112427645300000'
BROWN_PARTY_URL = 'https://www.bcrepublicans.net/contact'
TWO_RIVERS_COUNCIL_URL = 'https://www.two-rivers.org/citycouncil'
TWO_RIVERS_POLL_URL = 'https://www.two-rivers.org/clerk/page/polling-places'
TWO_RIVERS_ORDINANCE_URL = 'https://meetings.municode.com/adaHtmlDocument/index?cc=TWORIVRSWI&ip=False&me=7f330ca5db25423e8ee9dbcbc77975e9'
ASHLAND_CITY_ORDINANCE_URL = 'https://www.coawi.org/DocumentCenter/View/88/Chapter-3-Ordinance-for-Aldermanic-Districts-PDF'
CRAWFORD_DESOTO_URL = 'https://desotowi.com/home/elections-village-of-de-soto/'
SHEBOYGAN_TOWN_ELECTION_URL = 'https://www.townofsheboyganwi.gov/services/elections/index.php'


def mcd_name(name):
    """Remove only verified DOA workbook footnote markers, not place-name digits."""
    if name in FOOTNOTED_MCD_NAMES:
        return re.sub(r'\d+$', '', name)
    return name


def mcd_key(name):
    """Resolve the one verified DOA/LTSB spacing variant in Vilas County."""
    key = mcd_name(name).casefold()
    return "land o'lakes" if key == "land o' lakes" else key


def county_key(name):
    """January GIS uses underscores where July and DOA use spaces."""
    return re.sub(r'\s+', ' ', name.replace('_', ' ').replace('.', ' ')).strip().casefold()


def spreadsheet_rows(path):
    with zipfile.ZipFile(path) as archive:
        strings = [''.join(node.itertext()) for node in ET.fromstring(archive.read('xl/sharedStrings.xml'))]
        sheet = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
    for row in sheet.findall('.//m:sheetData/m:row', NS):
        cells = {}
        for cell in row.findall('m:c', NS):
            value = cell.find('m:v', NS)
            if value is None:
                continue
            column = re.match('[A-Z]+', cell.get('r')).group()
            cells[column] = strings[int(value.text)] if cell.get('t') == 's' else value.text
        yield cells


def ward_sets(path):
    by_county = defaultdict(set)
    for item in json.loads(path.read_text()):
        row = item.get('attributes', item)
        county = county_key(row['CNTY_NAME'])
        key = (row['CTV'], mcd_key(row['MCD_NAME']))
        by_county[county].add(key)
    return by_county


def ward_content_sha(path):
    fields = ('CNTY_NAME', 'MCD_NAME', 'CTV', 'ALDERID')
    rows = []
    for item in json.loads(path.read_text()):
        row = item.get('attributes', item)
        if set(row) != set(fields):
            raise ValueError(f'Ward row has unexpected fields: {sorted(row)}')
        rows.append({field: row[field] for field in fields})
    rows.sort(key=lambda row: tuple(row[field] for field in fields))
    canonical = json.dumps(rows, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def check_ward_snapshot(path, raw_sha, content_sha, label):
    if hashlib.sha256(path.read_bytes()).hexdigest() == raw_sha:
        return
    if ward_content_sha(path) != content_sha:
        raise ValueError(f'{label} ward snapshot changed; review before updating')


def check_manual_partial(county, existing, baseline):
    """Keep separately sourced additions while checking every GIS-derived seat."""
    additions = {
        'Fond du Lac': ['County party leadership team'],
        'Green': [],  # separately sourced executive officers, no added district seats
        'Juneau': [],  # separately sourced executive officers, no added district seats
        'Milwaukee': [],
        'Pierce': [f'City of River Falls Aldermanic District {number}' for number in (2, 3, 4)],
        'Portage': ['Village of Plover (at least one statutory election district)'],
        'Polk': [],
        'Rock': [],  # separately sourced executive officers, no added district seats
        'Sheboygan': [],  # separately sourced executive officers, no added district seats
        'St. Croix': ['City of River Falls Aldermanic District 1'],
    }
    if county not in additions:
        return False
    base_rows = baseline['precincts']
    extra_rows = existing['precincts'][len(base_rows):]
    assert existing['precincts'][:len(base_rows)] == base_rows, \
        f'{county}: source-derived district seats changed'
    assert [row['name'] for row in extra_rows] == additions[county], \
        f'{county}: manually reviewed additions changed'
    assert existing['sources'][:len(baseline['sources'])] == baseline['sources'], \
        f'{county}: source-derived citations changed'
    assert existing['coverage'] == 'partial', f'{county}: coverage changed'
    for field in ('seats', 'filled', 'empty', 'empty_no_filer', 'unknown'):
        added = sum(seat['status'] == field for row in extra_rows for seat in row['seats']) \
            if field != 'seats' else sum(len(row['seats']) for row in extra_rows)
        assert existing['totals'][field] == baseline['totals'][field] + added, \
            f'{county}: {field} total changed'
    assert existing['totals']['precincts'] == len(existing['precincts']), \
        f'{county}: precinct count changed'
    return True


def alder_sets(path):
    by_county = defaultdict(lambda: defaultdict(set))
    for item in json.loads(path.read_text()):
        row = item.get('attributes', item)
        by_county[county_key(row['CNTY_NAME'])][(row['CTV'], mcd_key(row['MCD_NAME']))].add(row['ALDERID'])
    return by_county


def build(county, rows, large_cities):
    precincts = []
    for row in rows:
        kind, name = row['B'][0], mcd_name(row['B'][2:])
        districts = large_cities.get((kind, mcd_key(name)))
        labels = [f'City of {name} Aldermanic District {number}' for number in districts] if districts else [f'{LABEL[kind]} of {name}']
        precincts.extend({'name': label, 'seats': [{'seat': 'Election-district committeeman or committeewoman', 'status': 'unknown'}]} for label in labels)
    count = len(precincts)
    if large_cities:
        cities = ', '.join(f'{name.title()} ({len(districts)})' for (_, name), districts in large_cities.items())
        coverage_note = f'All {count} statutory election districts are listed from the official municipality table and matching January and July 2026 clerk-submitted ward snapshots. Cities above 7,500 people use their aldermanic districts: {cities}. Current members and vacancies are unverified.'
        notes = 'Wis. Stat. § 8.17(1)(b) assigns one party committee representative per town, village, or city, except that a city over 7,500 people divided into aldermanic districts uses those districts. The 2020 Census count is used under Wis. Stat. § 990.01(29). Both 2026 LTSB ward snapshots list the same municipalities and aldermanic district numbers as the 2026 Department of Administration table, with no multi-county municipality in this county. The snapshots bracket the April 15 district reference date. This inventory uses no county committee election return or appointment roster. Officer roles are separate and are not double-counted. Occupancy and vacancy are not inferred from the district inventory.'
    else:
        coverage_note = f'All {count} statutory election districts are listed from the official municipality table and matching January and July 2026 clerk-submitted ward snapshots. Every 2020 Census municipality population is at most 7,500. Current members and vacancies are unverified.'
        notes = 'Wis. Stat. § 8.17(1)(b) assigns one party committee representative per town, village, or city unless its population exceeds 7,500. The 2020 Census count is used under Wis. Stat. § 990.01(29). Both 2026 LTSB ward snapshots list the same municipalities as the 2026 Department of Administration table, with no multi-county municipality in this county. The snapshots bracket the April 15 district reference date. This inventory uses no county committee election return or appointment roster. Officer roles are separate and are not double-counted. Occupancy and vacancy are not inferred from the district inventory.'
    return {
        'county': f'{county} County',
        'checked_at': '2026-11-28',
        'method': 'seat_allocation',
        'election': '2026 Wisconsin county party committee cycle; membership unverified',
        'as_of': '2026-07-01',
        'sources': [
            {'url': 'https://docs.legis.wisconsin.gov/statutes/statutes/8/17', 'title': 'Wisconsin Statutes § 8.17(1)(b), (5): one party representative per statutory election district', 'type': 'rules', 'as_of': '2026-11-28'},
            {'url': 'https://docs.legis.wisconsin.gov/statutes/statutes/990/01/29', 'title': 'Wisconsin Statutes § 990.01(29): population means the latest federal regular or special census', 'type': 'rules', 'as_of': '2026-11-28'},
            {'url': MCD_URL, 'title': 'Wisconsin Department of Administration official 2026 minor civil divisions, with 2020 Census populations', 'type': 'district_allocation', 'as_of': '2026-11-28', 'sha256': MCD_SHA},
            {'url': JAN_URL, 'title': 'Wisconsin Legislative Technology Services Bureau January 2026 municipal wards, county-clerk submissions', 'type': 'district_allocation', 'as_of': '2026-11-28'},
            {'url': JUL_URL, 'title': 'Wisconsin Legislative Technology Services Bureau July 2026 municipal wards, county-clerk submissions', 'type': 'district_allocation', 'as_of': '2026-11-28'},
        ],
        'precincts': precincts,
        'totals': {'precincts': count, 'seats': count, 'filled': 0, 'empty': 0, 'empty_no_filer': 0, 'unknown': count},
        'coverage': 'full',
        'coverage_note': coverage_note,
        'notes': notes
    }


def partial_rows(county, rows, january, july, january_alder, july_alder):
    """Retain only districts whose municipality and statutory unit are certain."""
    key = county_key(county)
    kept, large_cities, omitted = [], {}, []
    for row in rows:
        kind, name = row['B'][0], row['B'][2:]
        municipality = (kind, mcd_key(name))
        if row.get('C') == '*':
            omitted.append({'municipality': row['B'], 'reason': 'crosses a county line'})
        elif municipality not in january[key] or municipality not in july[key]:
            omitted.append({'municipality': row['B'], 'reason': 'not matched in both 2026 ward snapshots'})
        elif int(row['F']) <= 7500:
            kept.append(row)
        elif kind != 'C':
            omitted.append({'municipality': row['B'], 'reason': 'large town or village; combined-ward units unverified'})
        else:
            jan, jul = january_alder[key][municipality], july_alder[key][municipality]
            if not jan or '00' in jan or jan != jul:
                omitted.append({'municipality': row['B'], 'reason': 'city aldermanic units differ or are incomplete'})
            else:
                kept.append(row)
                large_cities[municipality] = sorted(jan)
    return kept, large_cities, omitted


def build_partial(county, rows, large_cities, omitted):
    doc = build(county, rows, large_cities)
    # A large town or village may contain several ward groups, but a wholly
    # in-county municipality has at least one statutory election district.
    # Portage and Sheboygan already carry separately reviewed minimum units.
    large_minimums = [] if county in ('Portage', 'Sheboygan') else [
        item for item in omitted
        if item['reason'] == 'large town or village; combined-ward units unverified'
    ]
    for item in large_minimums:
        kind, name = item['municipality'][0], mcd_name(item['municipality'][2:])
        doc['precincts'].append({
            'name': f'{LABEL[kind]} of {name} (at least one statutory election district)',
            'seats': [{'seat': 'Election-district committeeman or committeewoman',
                       'status': 'unknown'}],
        })
    for field in ('precincts', 'seats', 'unknown'):
        doc['totals'][field] += len(large_minimums)
    n = doc['totals']['seats']
    doc['coverage'] = 'partial'
    if large_minimums:
        doc['coverage_note'] = (
            f'This is a lower bound: {n} statutory districts include {len(rows)} '
            f'verified municipalities wholly within {county} County, plus one minimum unit '
            f'in each of {len(large_minimums)} large towns or villages. '
            f'{len(omitted)} municipality entries still need county-line or exact ward-group '
            'reconciliation. All member occupancy and vacancies are unverified.'
        )
        doc['notes'] = (
            'Wis. Stat. § 8.17(1)(b) assigns one party committeeperson per statutory election district. '
            'The 2026 DOA municipality table and January/July LTSB ward snapshots were checked together. '
            'This partial record excludes every municipality marked as crossing a county line and any '
            'municipality unmatched in either ward snapshot. For each wholly in-county town or village '
            'over 7,500 people with unknown ward combinations, it includes one minimum unit; additional '
            'units remain unverified. Cities over 7,500 are included only when their aldermanic district '
            'sets agree in both snapshots. The listed positions are a lower bound, not a countywide '
            'capacity or vacancy count.'
        )
        doc['omitted_municipalities'] = [
            {'municipality': item['municipality'],
             'reason': 'additional large-town or village ward-group units, if any, unverified'}
            if item in large_minimums else item
            for item in omitted
        ]
    else:
        doc['coverage_note'] = (
            f'This is a lower bound: {n} statutory districts are verified in {len(rows)} '
            f'municipalities wholly within {county} County and stable in both 2026 ward snapshots. '
            f'{len(omitted)} other municipality entries are omitted because county-line, ward, or '
            'large town/village rules need reconciliation. All member occupancy and vacancies are unverified.'
        )
        doc['notes'] = (
            'Wis. Stat. § 8.17(1)(b) assigns one party committeeperson per statutory election district. '
            'The 2026 DOA municipality table and January/July LTSB ward snapshots were checked together. '
            'This partial record excludes every municipality marked as crossing a county line, any '
            'municipality unmatched in either ward snapshot, and towns/villages over 7,500 people '
            'whose combined-ward districts were not independently established. Cities over 7,500 '
            'are included only when their aldermanic district sets agree in both snapshots. '
            'The listed positions are a lower bound, not a countywide capacity or vacancy count.'
        )
        doc['omitted_municipalities'] = omitted
    for source, digest in ((JAN_URL, JAN_SHA), (JUL_URL, JUL_SHA)):
        next(s for s in doc['sources'] if s['url'] == source)['sha256'] = digest
    return doc


def checked_partial(county, rows, large_cities, omitted, january, july, all_rows,
                    january_alder, july_alder):
    """Apply narrowly pinned, manually reviewed evidence to source-derived floors.

    The Two Rivers city records establish two distinct polling locations but
    do not prove the exact §5.15(6)(b) ward combinations on April 15;
    Sheboygan reports establish at least one town unit, not its exact April 15
    count. Brown's officer page establishes no statutory district occupancy.
    All other counties keep exact baseline checks.
    """
    doc = build_partial(county, rows, large_cities, omitted)
    if county == 'Ashland':
        assert doc['totals']['seats'] == 15 and len(rows) == 15
        assert omitted == [{'municipality': 'C Ashland', 'reason': 'crosses a county line'}]
        city = ('C', 'ashland')
        assert city in january[county_key(county)] and city in july[county_key(county)]
        for snapshot in (january_alder, july_alder):
            assert snapshot[county_key(county)][city] == {f'{n:02}' for n in range(1, 8)}
            assert snapshot['bayfield'][city] == {'01'}
        city_rows = [r for r in all_rows if r['B'] == 'C Ashland']
        assert len(city_rows) == 1 and city_rows[0].get('C') == '*' \
            and int(city_rows[0]['F']) == 7905
        doc['sources'].append({
            'url': ASHLAND_CITY_ORDINANCE_URL,
            'title': 'City of Ashland aldermanic-district ordinance: seven aldermanic districts; 2026 state ward snapshots assign Districts 2–7 only to Ashland County and District 1 to both counties',
            'type': 'district_allocation', 'as_of': '2026-11-28',
        })
        for number in range(2, 8):
            doc['precincts'].append({
                'name': f'City of Ashland Aldermanic District {number}',
                'seats': [{'seat': 'Election-district committeeman or committeewoman',
                           'status': 'unknown'}],
            })
        for field in ('precincts', 'seats', 'unknown'):
            doc['totals'][field] += 6
        doc['omitted_municipalities'] = [{
            'municipality': 'C Ashland Aldermanic District 1',
            'reason': 'district crosses Ashland/Bayfield county line; member county of residence unverified',
        }]
        doc['coverage_note'] = ('Lower bound: 21 statutory positions are listed, including six City of Ashland aldermanic districts wholly in Ashland County. City District 1 crosses the Bayfield line and its county committee assignment is unresolved. All occupant and vacancy statuses are unknown.')
        doc['notes'] = ('Wis. Stat. § 8.17(1)(b) assigns one party representative per statutory election district, and § 8.17(5)(a) places members on the county committee where they reside. The pinned 2026 DOA municipality table and January/July ward snapshots establish 15 baseline municipal units and City of Ashland aldermanic Districts 2–7 entirely in Ashland County. The city ordinance establishes seven aldermanic districts. District 1 has wards in both Ashland and Bayfield counties in both state snapshots; without a member roster its county committee assignment cannot be determined. The 21 listed positions are a county lower bound, not an occupancy or vacancy count.')
    elif county == 'Bayfield':
        assert doc['totals']['seats'] == 28 and len(rows) == 28
        assert omitted == [{'municipality': 'C Ashland', 'reason': 'crosses a county line'}]
        city = ('C', 'ashland')
        for snapshot in (january_alder, july_alder):
            assert snapshot[county_key(county)][city] == {'01'}
            assert snapshot['ashland'][city] == {f'{n:02}' for n in range(1, 8)}
        city_rows = [r for r in all_rows if r['B'] == 'C Ashland']
        assert len(city_rows) == 1 and city_rows[0].get('C') == '*'
        doc['sources'].append({
            'url': ASHLAND_CITY_ORDINANCE_URL,
            'title': 'City of Ashland aldermanic-district ordinance: seven aldermanic districts; 2026 state ward snapshots show part of District 1 in Bayfield County',
            'type': 'district_allocation', 'as_of': '2026-11-28',
        })
        doc['omitted_municipalities'] = [{
            'municipality': 'C Ashland Aldermanic District 1',
            'reason': 'district crosses Ashland/Bayfield county line; member county of residence unverified',
        }]
        doc['coverage_note'] = ('Lower bound: 28 statutory districts are verified wholly in Bayfield County. Part of City of Ashland Aldermanic District 1 lies in Bayfield County, but the district crosses into Ashland County and its committee member county of residence is unverified. All occupant and vacancy statuses are unknown.')
        doc['notes'] = ('Wis. Stat. § 8.17(1)(b) assigns one party representative per statutory election district, and § 8.17(5)(a) places members on the county committee where they reside. The pinned 2026 DOA municipality table and January/July ward snapshots establish 28 wholly Bayfield County municipal units. The city ordinance establishes seven City of Ashland aldermanic districts. Both state snapshots show only District 1 reaching Bayfield County; District 1 also has wards in Ashland County. Without a member roster its county committee assignment cannot be determined. The 28 listed positions are a lower bound, not an occupancy or vacancy count.')
    elif county == 'Manitowoc':
        assert doc['totals']['seats'] == 37 and len(rows) == 28
        assert {'municipality': 'C Two Rivers', 'reason': 'city aldermanic units differ or are incomplete'} in omitted
        assert {'municipality': 'C Kiel', 'reason': 'crosses a county line'} in omitted
        two_rivers_rows = [r for r in all_rows if r['B'] == 'C Two Rivers']
        assert len(two_rivers_rows) == 1 and int(two_rivers_rows[0]['F']) > 7500
        assert ('C', 'two rivers') in january[county_key(county)]
        assert ('C', 'two rivers') in july[county_key(county)]
        doc['sources'].extend([
            {'url': TWO_RIVERS_COUNCIL_URL,
             'title': 'City of Two Rivers council page: all nine council members run at large, so the city has no aldermanic election districts',
             'type': 'rules', 'as_of': '2026-11-28'},
            {'url': 'https://docs.legis.wisconsin.gov/statutes/statutes/5/ii/15/6/b',
             'title': 'Wisconsin Statutes § 5.15(6)(b): governing body may combine wards by resolution; in cities below 35,000 the resolution persists until changed or a new ward division',
             'type': 'rules', 'as_of': '2026-11-28'},
            {'url': 'https://d3n9y02raazwpg.cloudfront.net/two-rivers/022a8c68-b9b1-11eb-8549-0050569183fa-ce59118b-c5b5-41be-a69f-afa8d4cccbcf-1633118792.pdf',
             'title': 'Two Rivers adopted October 18, 2021 ward-division ordinance: Wards 1–5 and 6–8 have separate common polling places and combined returns',
             'type': 'district_allocation', 'as_of': '2021-10-18'},
            {'url': TWO_RIVERS_ORDINANCE_URL,
             'title': 'Two Rivers City Council December 1, 2025 adopted Ordinance 25-235: Wards 6–8 have one combined polling place',
             'type': 'district_allocation', 'as_of': '2025-12-01'},
            {'url': TWO_RIVERS_POLL_URL,
             'title': 'Two Rivers City Clerk polling places: Wards 1–5 and Wards 6–8 use separate shared polling locations; checked November 28, 2026',
             'type': 'district_allocation', 'as_of': '2026-11-28'},
        ])
        for name in ('City of Two Rivers Wards 1–5 (at least one district)',
                     'City of Two Rivers Wards 6–8 (at least one district)'):
            doc['precincts'].append({
                'name': name,
                'seats': [{'seat': 'Election-district committeeman or committeewoman',
                           'status': 'unknown'}],
            })
        for field in ('precincts', 'seats', 'unknown'):
            doc['totals'][field] += 2
        doc['omitted_municipalities'] = [
            {'municipality': 'C Kiel', 'reason': 'crosses a county line'},
            {'municipality': 'C Two Rivers', 'reason': 'additional ward or formally combined-ward units, if any, unverified on April 15, 2026'},
        ]
        doc['coverage_note'] = ('This is a lower bound: 39 statutory districts are documented in 29 Manitowoc County municipalities. '
                                'Two Rivers contributes at least one district at each of its two polling locations; its exact '
                                'April 15 ward combinations remain unverified. City of Kiel crosses the county line and remains '
                                'unresolved. All member occupancy and vacancies are unverified.')
        doc['notes'] = ('Wis. Stat. § 8.17(1)(b) assigns one party committeeperson per statutory election district. '
                        'The 2026 DOA municipality table and January/July LTSB ward snapshots establish the 37 baseline units. '
                        'Two Rivers has more than 7,500 residents and elects its council at large; the statute therefore uses '
                        'each ward or formally combined-ward polling-place group on April 15. The city adopted an ordinance in '
                        'December 2025 placing Wards 6–8 at one location and currently lists Wards 1–5 at a second location. '
                        'Wis. Stat. § 5.15(6)(b) calls for a governing-body resolution to combine wards for voting; an April 15, 2026 '
                        'resolution or reporting-unit record was not verified. The two separate locations establish at least one '
                        'district each, but not exactly two citywide. No committee occupants are inferred. '
                        'Kiel crosses a county line and its Manitowoc County statutory district count remains unverified. '
                        'The listed positions are a lower bound, not a countywide capacity or vacancy count.')
    elif county == 'Crawford':
        assert doc['totals']['seats'] == 21
        assert omitted == [{'municipality': 'V De Soto', 'reason': 'crosses a county line'}]
        village_rows = [r for r in all_rows if r['B'] == 'V De Soto']
        assert len(village_rows) == 1 and village_rows[0].get('C') == '*' \
            and int(village_rows[0]['F']) <= 7500
        doc['sources'].append({
            'url': CRAWFORD_DESOTO_URL,
            'title': 'Village of De Soto 2026 election page: Ward 1 is in Vernon County and Ward 2 in Crawford County; both use one village polling place',
            'type': 'district_allocation', 'as_of': '2026-11-28',
        })
        doc['omitted_municipalities'] = [{
            'municipality': 'V De Soto',
            'reason': 'one village election district spans Crawford and Vernon Counties; member county of residence unverified',
        }]
        doc['coverage_note'] = ('Lower bound: 21 statutory districts are wholly in Crawford County. Village of De Soto spans Crawford and Vernon Counties; the party member’s county of residence, and therefore county committee assignment, is unverified. All occupants and vacancies remain unknown.')
        doc['notes'] += (' The village’s 2026 election page assigns Ward 1 to Vernon County and Ward 2 to Crawford County, with both at one village polling place. Under § 8.17(1)(b), the village is one statutory election district; § 8.17(5)(a) places a member on the county committee where they reside. Without a member roster or residence evidence, its seat cannot be assigned to Crawford or Vernon. Ward 2 is not an additional county seat.')
    elif county == 'Sheboygan':
        assert doc['totals']['seats'] == 41 and len(rows) == 27
        town_rows = [r for r in all_rows if r['B'] == 'T Sheboygan']
        assert len(town_rows) == 1 and int(town_rows[0]['F']) == 8136 \
            and town_rows[0].get('C') != '*', 'Pinned DOA Town of Sheboygan row changed'
        assert omitted == [{'municipality': 'T Sheboygan',
                            'reason': 'large town or village; combined-ward units unverified'}]
        town = ('T', 'sheboygan')
        assert town in january[county_key(county)] and town in july[county_key(county)]
        # The pinned DOA workbook has 8,136 residents in the town. Its 2025
        # notice names one polling place for wards 1-11; the county's April 7,
        # 2026 report groups those wards. Neither fixes the April 15 count.
        assert not any(p['name'] == 'Town of Sheboygan (at least one statutory election district)'
                       for p in doc['precincts'])
        doc['sources'].extend([
            {'url': SHEBOYGAN_TOWN_CENSUS_URL,
             'title': 'U.S. Census Bureau 2020 census population for Town of Sheboygan: 8,136; exceeds §8.17 large-town threshold',
             'type': 'district_allocation', 'as_of': '2020-04-01'},
            {'url': SHEBOYGAN_TOWN_POLL_URL,
             'title': 'Town of Sheboygan April 1, 2025 polling-place notice: wards 1–11 at Town Hall Community Center',
             'type': 'district_allocation', 'as_of': '2025-04-01'},
            {'url': SHEBOYGAN_COUNTY_RESULT_URL,
             'title': 'Sheboygan County April 7, 2026 spring election report: PDF title says Certification Report but contents say Unofficial Election Results; Town wards 1–11 grouped, April 15 polling-place count unverified',
             'type': 'district_allocation', 'as_of': '2026-04-07'},
            {'url': SHEBOYGAN_TOWN_ELECTION_URL,
             'title': 'Town of Sheboygan 2026 elections page: election day is at the Community Center; formal April 15 ward combinations are not listed',
             'type': 'source_directory', 'as_of': '2026-11-28'},
        ])
        doc['precincts'].append({
            'name': 'Town of Sheboygan (at least one statutory election district)',
            'seats': [{'seat': 'Election-district committeeman or committeewoman',
                       'status': 'unknown'}],
        })
        for field in ('precincts', 'seats', 'unknown'):
            doc['totals'][field] += 1
        doc['coverage_note'] = ('This is a lower bound: 42 statutory districts are verified in 28 municipalities wholly within Sheboygan County. Town of Sheboygan contributes at least one; any additional §8.17 units on April 15, 2026 remain unverified. All member occupancy and vacancies are unverified.')
        doc['notes'] = doc['notes'].replace(
            'This partial record excludes every municipality marked as crossing a county line, any municipality unmatched in either ward snapshot, and towns/villages over 7,500 people whose combined-ward districts were not independently established.',
            'This partial record excludes every municipality marked as crossing a county line and any municipality unmatched in either ward snapshot. Large towns and villages are excluded unless a separately documented minimum unit is included; the Town of Sheboygan contributes one such lower-bound unit.')
        doc['notes'] += (' Town of Sheboygan had 8,136 residents in the 2020 Census, so § 8.17 uses each ward or formally combined-ward polling-place group on April 15. Its 2025 municipal notice listed wards 1–11 at one polling place, the county reported those wards together on April 7, 2026, and the town’s current elections page says election day is always at the Community Center. That county report labels its results unofficial. A shared physical polling location or grouped result does not itself prove a formal § 5.15(6)(b) ward combination. These sources establish at least one town unit, not the exact April 15 number or member occupancy.')
        doc['omitted_municipalities'] = [
            {'municipality': 'T Sheboygan',
             'reason': 'additional large-town combined-ward units, if any, unverified on April 15, 2026'}]
    elif county == 'Brown':
        assert doc['totals']['seats'] == 19 and len(omitted) == 12
        doc['sources'].append({
            'url': BROWN_PARTY_URL,
            'title': 'Republican Party of Brown County contact page: executive committee officers and at-large members; no statutory election-district member assignments',
            'type': 'source_directory', 'as_of': '2026-11-28',
        })
        doc['coverage_note'] += (' The county party separately publishes nine executive committee names, but none are tied to a statutory election district in that source.')
        doc['notes'] += (' The Brown County Republican Party contact page lists five executive officers and four at-large members; it does not identify which, if any, of the statutory district seats they occupy. Therefore no statutory member status changes were made.')
        leaders = [
            ('Chairman', 'Douglas Reich'), ('First Vice Chair', 'Matt Roeser'),
            ('Second Vice Chair', 'Dixon Wolfe'), ('Secretary', 'Robin Saldana'),
            ('Treasurer', 'Jeffrey Edgecombe'), ('Member at Large 1', 'Myra Geraldson'),
            ('Member at Large 2', 'Franklin Pride'), ('Member at Large 3', 'Steven Graham'),
            ('Member at Large 4', 'Chris Wery'),
        ]
        doc['verified_leadership'] = [
            {'role': 'Brown County ' + role, 'name': name,
             'source_url': BROWN_PARTY_URL, 'checked_at': '2026-11-28'}
            for role, name in leaders
        ]
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mcd', type=Path, required=True)
    parser.add_argument('--january', type=Path, required=True)
    parser.add_argument('--july', type=Path, required=True)
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--write-partial', action='store_true',
                        help='create missing county lower-bound inventories; never replace existing records')
    parser.add_argument('--refresh-footnotes', action='store_true',
                        help='guardedly refresh existing partial inventories after normalizing DOA footnotes')
    args = parser.parse_args()
    assert hashlib.sha256(args.mcd.read_bytes()).hexdigest() == MCD_SHA, 'MCD workbook edition changed; review before updating'
    check_ward_snapshot(args.january, JAN_SHA, JAN_CONTENT_SHA, 'January')
    check_ward_snapshot(args.july, JUL_SHA, JUL_CONTENT_SHA, 'July')
    january = ward_sets(args.january)
    july = ward_sets(args.july)
    january_alder = alder_sets(args.january)
    july_alder = alder_sets(args.july)
    by_county = defaultdict(list)
    for row in spreadsheet_rows(args.mcd):
        if row.get('B', '').startswith(('T ', 'V ', 'C ')) and row.get('D') and row.get('F'):
            by_county[row['D']].append(row)
    eligible = []
    verified = 0
    for county, rows in sorted(by_county.items()):
        expected = {(r['B'][0], mcd_key(r['B'][2:])) for r in rows}
        if any(r.get('C') == '*' for r in rows):
            continue
        if expected != january[county_key(county)] or expected != july[county_key(county)]:
            continue
        large_cities = {}
        large = [row for row in rows if int(row['F']) > 7500]
        if any(row['B'][0] != 'C' for row in large):
            continue
        for row in large:
            key = ('C', mcd_key(row['B'][2:]))
            jan = january_alder[county_key(county)][key]
            jul = july_alder[county_key(county)][key]
            if not jan or '00' in jan or jan != jul:
                break
            large_cities[key] = sorted(jan)
        if len(large_cities) != len(large):
            continue
        slug = re.sub('[^a-z0-9]+', '-', county.lower()).strip('-') + '-county'
        target = ROOT / 'states/wi/committee' / f'{slug}.json'
        if target.exists():
            existing = json.loads(target.read_text())
            if any(source['url'] == JAN_URL for source in existing.get('sources', [])):
                baseline = build(county, rows, large_cities)
                if county == 'Lincoln' and existing.get('verified_leadership'):
                    # Lincoln's checked party leaders are additional evidence,
                    # separate from these source-derived district positions.
                    assert existing['precincts'] == baseline['precincts'] and \
                           existing['totals'] == baseline['totals'] and \
                           existing['coverage'] == 'full', \
                           f'Lincoln district inventory differs from current inputs: {target}'
                else:
                    assert existing == baseline, f'Generated inventory differs from current inputs: {target}'
                verified += 1
            continue
        eligible.append((county, rows, large_cities, target))
    print('Existing state-source inventories verified:', verified)
    print('Eligible missing counties:', ', '.join(f'{county} ({len(rows)} municipalities)' for county, rows, _, _ in eligible))
    if args.write:
        for county, rows, large_cities, target in eligible:
            target.write_text(json.dumps(build(county, rows, large_cities), indent=2, ensure_ascii=False) + '\n')
            print('Wrote', target)
    if args.write_partial or args.refresh_footnotes:
        partial_verified = 0
        for county, rows in sorted(by_county.items()):
            slug = re.sub('[^a-z0-9]+', '-', county.lower()).strip('-') + '-county'
            target = ROOT / 'states/wi/committee' / f'{slug}.json'
            kept, cities, omitted = partial_rows(county, rows, january, july, january_alder, july_alder)
            if target.exists():
                existing = json.loads(target.read_text())
                if 'omitted_municipalities' in existing:
                    expected_doc = checked_partial(county, kept, cities, omitted, january, july, rows,
                                                   january_alder, july_alder)
                    if existing != expected_doc and args.refresh_footnotes:
                        old_rows = {p['name']: p for p in existing['precincts']}
                        new_rows = {p['name']: p for p in expected_doc['precincts']}
                        if (existing['method'] != 'seat_allocation' or existing['coverage'] != 'partial'
                            or existing['sources'] != expected_doc['sources']
                            or not all(p['seats'] == new_rows.get(name, {}).get('seats')
                                       for name, p in old_rows.items())
                            or any(s['status'] != 'unknown' for p in existing['precincts']
                                   for s in p['seats'])
                            or existing['totals']['seats'] > expected_doc['totals']['seats']):
                            raise ValueError(f'Existing partial inventory needs manual review: {target}')
                        target.write_text(json.dumps(expected_doc, indent=2, ensure_ascii=False) + '\n')
                        existing = expected_doc
                        print('Refreshed footnoted municipalities:', county,
                              expected_doc['totals']['seats'], 'unknown seats')
                    assert existing == expected_doc or check_manual_partial(county, existing, expected_doc), \
                        f'Partial inventory differs from current inputs: {target}'
                    partial_verified += 1
                continue
            if args.refresh_footnotes and not args.write_partial:
                continue
            if not kept:
                print('No defensible partial units:', county)
                continue
            doc = checked_partial(county, kept, cities, omitted, january, july, rows,
                                  january_alder, july_alder)
            target.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
            print('Wrote partial', target, doc['totals']['seats'], 'seats in',
                  len(kept), 'of', len(rows), 'municipalities checked')
        print('Existing lower-bound inventories verified:', partial_verified)


if __name__ == '__main__':
    main()
