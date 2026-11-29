#!/usr/bin/env python3
"""Verify the Maine GOP Washington County officer page without inferring vacancies.

The filename is retained for existing callers. Cumberland and York now have
richer county-party records, so this legacy state-party importer must never
rewrite them. For Cumberland, review the county party /about page and the live
town-chair CSV linked from https://www.ccrcme.com/town-committees; preserve
municipal delegate occupancy as unknown, then rebuild the Maine aggregate.

Save the public Maine GOP Washington County resource page as HTML, then run:
  python3 -I war_map/tools/import-maine-cumberland-york-washington-leadership.py DIRECTORY
Add --write after reviewing the source checks. The page is undated; officer
roles are partial context and do not establish municipal delegate capacity.
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKED = '2026-11-28'
PAGES = {
    'washington': (
        'party-resources-washington-county',
        '12b728172d75113ca4bae8e212ca6577399aa9730be35d43a05827770fcf8c97',
        [('David Whitney', 'CHAIR'), ('Shane Curtis', 'Vice Chair'),
         ('Mary Roukas', 'Secretary'), ('Dave Burns', 'Treasurer'),
         ('', 'Events Coordinator')]),
}


def pairs(raw):
    page = raw.decode('utf-8')
    matches = re.findall(r'<h4 class="ui-e-title">(.*?)</h4><div class="ui-e-subtitle">(.*?)</div>',
                         page, re.S)
    clean = lambda value: html.unescape(re.sub(r'<[^>]+>', '', value)).strip()
    return [(clean(name), clean(role)) for name, role in matches]


def build(slug, original, url, digest, leaders):
    if slug != 'washington':
        raise ValueError(f'{slug}: superseded county record; use county-party sources')
    doc = dict(original)
    source = {'url': url,
              'title': f'Maine GOP {slug.title()} County officer page; publication date not stated',
              'type': 'roster', 'as_of': CHECKED, 'sha256': digest}
    doc['sources'] = [item for item in doc['sources'] if item['url'] != url] + [source]
    names = [('Chair' if role == 'CHAIR' else role, name)
             for name, role in leaders if role in ('CHAIR', 'Vice Chair', 'Secretary', 'Treasurer')]
    doc['verified_leadership'] = [
        {'role': role, 'name': name, 'source_url': url, 'checked_at': CHECKED}
        for role, name in names]
    if slug in ('cumberland', 'york'):
        if original['method'] not in ('none_found', 'roster') or original['coverage'] != 'partial':
            raise ValueError(f'{slug}: existing delegate evidence needs manual review')
        if original['precincts'] and original['precincts'][0]['name'] != 'County party leadership roles displayed by state party':
            raise ValueError(f'{slug}: existing precincts need manual review')
        seats = [{'seat': role, 'status': 'filled', 'source_url': url,
                  'source_checked_at': CHECKED} for role, _ in names]
        doc['method'] = 'roster'
        doc['election'] = 'County party leadership; 2026 municipal-delegate cycle unverified'
        doc['as_of'] = CHECKED
        doc['precincts'] = [{'name': 'County party leadership roles displayed by state party',
                             'seats': seats}]
        doc['totals'] = {'precincts': 1, 'seats': 4, 'filled': 4,
                         'empty': 0, 'empty_no_filer': 0, 'unknown': 0}
        doc['coverage_note'] = ('The state party page names four county officers, checked '
                                'November 28, 2026. The municipal delegate allocation, '
                                'elected delegates, and current vacancies remain unverified.')
        doc['notes'] = original['notes'] + (' The Maine GOP county resource page names the '
            'chair, vice chair, secretary, and treasurer. Its undated listing is a partial '
            'officer snapshot; it does not supply the county delegate roster or capacity. '
            'The listed officers are roles, not a distinct-person delegate count.')
    else:
        if original['method'] != 'seat_allocation' or original['coverage'] != 'partial' or \
           [s['seat'] for s in original['precincts'][0]['seats']] != [
               'Chair', 'Vice Chair', 'Secretary', 'Treasurer',
               'State Committeeman', 'State Committeewoman']:
            raise ValueError('Washington executive role allocation changed')
        seats = [dict(s) for s in original['precincts'][0]['seats']]
        for seat in seats[:4]:
            if seat['status'] not in ('unknown', 'filled'):
                raise ValueError('Washington officer role status needs manual review')
            holder = dict(names)[seat['seat']]
            seat.update(status='filled', source_url=url, source_checked_at=CHECKED,
                        holder=holder)
        doc['precincts'] = [{'name': original['precincts'][0]['name'], 'seats': seats}]
        doc['totals'] = {'precincts': 1, 'seats': 6, 'filled': 4,
                         'empty': 0, 'empty_no_filer': 0, 'unknown': 2}
        doc['coverage_note'] = ('The county bylaws establish six executive roles; the state '
                                'GOP page names four county officers, checked November 28, '
                                '2026. State committee representatives, municipal delegates, '
                                'full capacity, and current vacancies remain unverified.')
        doc['notes'] = original['notes'] + (' The current Maine GOP county resource page '
            'names the four officers authorized in the county bylaws. Its undated listing '
            'does not identify the two state committee representatives or county delegates.')
    return doc


def validate_record(slug, doc, url, digest, leaders):
    if slug != 'washington':
        raise ValueError(f'{slug}: superseded county record; use county-party sources')
    source = next((s for s in doc['sources'] if s['url'] == url), None)
    if not source or source.get('sha256') != digest or source.get('as_of') != CHECKED:
        raise ValueError(f'{slug}: county source does not match reviewed page')
    expected_leaders = [
        {'role': 'Chair' if role == 'CHAIR' else role, 'name': name,
         'source_url': url, 'checked_at': CHECKED}
        for name, role in leaders if role in ('CHAIR', 'Vice Chair', 'Secretary', 'Treasurer')]
    if doc.get('verified_leadership') != expected_leaders or doc['coverage'] != 'partial':
        raise ValueError(f'{slug}: leadership or coverage differs from reviewed page')
    if slug in ('cumberland', 'york'):
        expected_seats = [{'seat': item['role'], 'status': 'filled',
                           'source_url': url, 'source_checked_at': CHECKED}
                          for item in expected_leaders]
        if doc['method'] != 'roster' or doc['as_of'] != CHECKED or \
           doc['precincts'] != [{'name': 'County party leadership roles displayed by state party',
                                 'seats': expected_seats}] or \
           doc['totals'] != {'precincts': 1, 'seats': 4, 'filled': 4,
                             'empty': 0, 'empty_no_filer': 0, 'unknown': 0}:
            raise ValueError(f'{slug}: stored officer roles differ from reviewed page')
    else:
        seats = doc['precincts'][0]['seats']
        if doc['method'] != 'seat_allocation' or \
           [s['seat'] for s in seats] != ['Chair', 'Vice Chair', 'Secretary', 'Treasurer',
                                         'State Committeeman', 'State Committeewoman'] or \
           any(s != {'seat': expected_leaders[i]['role'], 'status': 'filled',
                     'source_url': url, 'source_checked_at': CHECKED,
                     'holder': expected_leaders[i]['name']}
               for i, s in enumerate(seats[:4])) or \
           any(s['status'] != 'unknown' for s in seats[4:]) or \
           doc['totals'] != {'precincts': 1, 'seats': 6, 'filled': 4,
                             'empty': 0, 'empty_no_filer': 0, 'unknown': 2}:
            raise ValueError('Washington stored officer roles differ from reviewed page')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    print('cumberland, york: skipped; newer county-party evidence supersedes this importer')
    for slug, (path_slug, digest, expected) in PAGES.items():
        raw = (args.directory / f'mainegop-{slug}-20261128.html').read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest or pairs(raw) != expected:
            raise ValueError(f'{slug}: reviewed Maine GOP page changed')
        url = f'https://mainegop.com/{path_slug}/'
        path = ROOT / 'states/me/committee' / f'{slug}-county.json'
        original = json.loads(path.read_text())
        if original['county'] != f'{slug.title()} County':
            raise ValueError(f'{slug}: county name changed')
        if args.write:
            if not original.get('verified_leadership'):
                updated = build(slug, original, url, digest, expected)
                path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + '\n')
                original = updated
        validate_record(slug, original, url, digest, expected)
        print(f'{slug}: four named county officer roles; delegate occupancy unverified')


if __name__ == '__main__':
    main()
