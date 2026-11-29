#!/usr/bin/env python3
"""Roll up a state's county committee files into war_map/states/<st>/committee.json.

Usage (from the repository root): python3 -I war_map/tools/build-state-committee.py [--check] [st ...]

Each war_map/states/<st>/committee/<county-slug>.json follows the format in
war_map/committee/README.md. This script checks that every file's totals equal the counts of its
seats, then writes `totals` (complete county inventories only) and a `counties` table into the
state's committee.json, keeping its hand-written `structure` block. With --check,
it compares the would-be output without writing. Exits non-zero on any error.
"""
import argparse, json, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUSES = ('filled', 'empty', 'empty_no_filer', 'unknown')
METHODS = ('roster', 'election_results', 'candidate_listing', 'seat_allocation', 'none_found')


def check(path, d):
    errs = []
    for k in ('county', 'checked_at', 'method', 'sources', 'precincts', 'totals'):
        if k not in d: errs.append(f'missing {k}')
    if errs: return errs
    if d['method'] not in METHODS: errs.append(f"bad method {d['method']}")
    if d['method'] != 'none_found' and not d['sources']: errs.append('no sources')
    for label in ('checked_at', 'as_of'):
        try: date.fromisoformat(d[label])
        except (KeyError, TypeError, ValueError): errs.append(f'invalid {label} date')
    if d.get('coverage', 'full') not in ('full', 'partial'): errs.append('bad coverage')
    for s in d['sources']:
        if not s.get('url', '').startswith(('https://', 'http://')) or not s.get('as_of'):
            errs.append('source without web URL or as_of')
    leadership_entries = set()
    for leader in d.get('verified_leadership', []):
        if not leader.get('role') or not leader.get('name') or not leader.get('source_url', '').startswith(('https://', 'http://')):
            errs.append('verified leadership needs role, name and source URL')
        try: date.fromisoformat(leader['checked_at'])
        except (KeyError, TypeError, ValueError): errs.append('verified leadership needs a checked date')
        entry = (leader.get('role'), leader.get('name'))
        if entry in leadership_entries: errs.append('duplicate verified leadership entry')
        leadership_entries.add(entry)
    n = {k: 0 for k in STATUSES}
    source_urls = {source.get('url') for source in d['sources']}
    for p in d['precincts']:
        for s in p.get('seats', []):
            if s.get('status') not in STATUSES: errs.append(f"bad status in {p.get('name')}")
            else: n[s['status']] += 1
            if 'holder' in s:
                if s.get('status') != 'filled' or not isinstance(s['holder'], str) or not s['holder'].strip():
                    errs.append(f"holder needs a filled seat and nonempty name in {p.get('name')}")
                if s.get('source_url') not in source_urls:
                    errs.append(f"holder source is absent from county sources in {p.get('name')}")
                try:
                    checked = date.fromisoformat(s['source_checked_at'])
                    if checked > date.fromisoformat(d['checked_at']) or checked > date.today():
                        errs.append(f"holder check date is after county check or today in {p.get('name')}")
                except (KeyError, TypeError, ValueError):
                    errs.append(f"holder needs a valid checked date in {p.get('name')}")
    seats = sum(n.values())
    if seats and 'coverage' not in d:
        errs.append('seat inventory needs explicit full or partial coverage')
    if d['method'] == 'none_found' and any(n[k] for k in ('filled', 'empty', 'empty_no_filer')):
        errs.append('none_found cannot establish a seat status')
    if d['method'] == 'candidate_listing' and any(n[k] for k in ('filled', 'empty')):
        errs.append('candidate_listing cannot establish a winner or empty seat')
    if d['method'] == 'seat_allocation':
        source_types = {s.get('type') for s in d['sources']}
        if (n['filled'] or n['empty']) and not source_types.intersection({'roster', 'results'}):
            errs.append('seat_allocation needs a roster or results source for filled or empty seats')
        if n['empty_no_filer'] and 'candidate_listing' not in source_types:
            errs.append('seat_allocation needs a candidate listing for no-filer seats')
    t = d['totals']
    if t.get('precincts', 0) != len(d['precincts']): errs.append(f"totals.precincts {t.get('precincts')} != {len(d['precincts'])}")
    if t.get('seats', 0) != seats: errs.append(f"totals.seats {t.get('seats')} != {seats}")
    for k in STATUSES:
        if t.get(k, 0) != n[k]: errs.append(f'totals.{k} {t.get(k)} != {n[k]}')
    return errs


def check_cross_county(d, county_names):
    """Validate state-level district seats without adding them to county totals."""
    errs = []
    if not d: return errs
    try:
        checked = date.fromisoformat(d['checked_at'])
        date.fromisoformat(d['as_of'])
        if checked > date.today(): errs.append('future checked_at')
        if d['coverage'] != 'partial': errs.append('cross-county coverage must be partial')
        urls = {source['url'] for source in d['sources']}
        if not urls or any(not url.startswith(('https://', 'http://')) for url in urls):
            errs.append('invalid or missing source URLs')
        counts = {status: 0 for status in STATUSES}
        for district in d['districts']:
            counties = district['counties']
            if len(set(counties)) < 2 or any(county not in county_names for county in counties):
                errs.append(f"{district['name']}: must span two indexed counties")
            for seat in district['seats']:
                status = seat['status']
                if status not in counts:
                    errs.append(f'{district["name"]}: bad status {status}')
                    continue
                counts[status] += 1
                if 'holder' in seat:
                    if status != 'filled' or seat['source_url'] not in urls or date.fromisoformat(seat['source_checked_at']) > checked:
                        errs.append(f'{district["name"]}: holder lacks a valid source')
        totals = d['totals']
        if totals['districts'] != len(d['districts']) or totals['seats'] != sum(counts.values()):
            errs.append('cross-county district or seat total mismatch')
        for status, count in counts.items():
            if totals[status] != count: errs.append(f'cross-county {status} total mismatch')
    except (KeyError, TypeError, ValueError) as error:
        errs.append(f'invalid cross-county record: {error}')
    return errs


def build(st, check_only=False):
    base = os.path.join(ROOT, 'states', st)
    folder = os.path.join(base, 'committee')
    if not os.path.isdir(folder): print(f'{st}: no committee folder'); return True
    index = json.load(open(os.path.join(base, 'index.json')))
    names = {c['slug']: c['name'] for c in index['counties']}
    out_path = os.path.join(base, 'committee.json')
    out = json.load(open(out_path)) if os.path.exists(out_path) else {'state': st.upper()}
    total = {'seats': 0, 'precincts': 0, **{k: 0 for k in STATUSES}}
    rows, ok = [], True
    for f in sorted(os.listdir(folder)):
        if not f.endswith('.json'): continue
        slug = f[:-5]
        d = json.load(open(os.path.join(folder, f)))
        errs = ([f'unknown county slug {slug}'] if slug not in names else []) + check(f, d)
        if errs: ok = False; print(f'{st}/{f}: ' + '; '.join(errs)); continue
        t = d['totals']
        coverage = d.get('coverage', 'full') if t['seats'] else 'partial'
        coverage_note = d.get('coverage_note') or ('Current committee seat inventory is unverified.' if not t['seats'] else None)
        rows.append({'slug': slug, 'name': names[slug], 'method': d['method'], 'election': d.get('election'),
                     'as_of': d.get('as_of'), 'checked_at': d['checked_at'],
                     'totals': {k: t.get(k, 0) for k in ('precincts', 'seats', *STATUSES)},
                     'coverage': coverage, 'coverage_note': coverage_note,
                     **({'verified_leadership': d['verified_leadership']} if d.get('verified_leadership') else {})})
        # A partial seat list (e.g. contested districts only) would distort the state's shares.
        if d['precincts'] and d.get('coverage', 'full') == 'full':
            for k in total: total[k] += t.get(k, 0)
    if not ok:
        print(f'{st}: validation failed; committee.json was not changed')
        return False
    cross_errors = check_cross_county(out.get('cross_county'), set(names.values()))
    if cross_errors:
        print(f'{st}/cross_county: ' + '; '.join(cross_errors))
        return False
    out['counties'] = rows
    out['counties_total'] = len(names)
    out['counties_counted'] = sum(1 for r in rows if r['totals']['seats'] and r['coverage'] == 'full')
    out['totals'] = total if total['seats'] else None
    out['notes'] = (
        f'No complete county committee seat inventory has been verified in this state (0 of {len(names)} counties). '
        'A county file with zero seats or partial coverage is not a vacancy count.'
        if not total['seats'] else
        'State totals include only counties with a complete seat list. Counties with no inventory or partial lists are excluded. '
        'Election outcomes may not reflect later appointments. Seat status follows war_map/committee/README.md.'
    )
    if st == 'md' and total['seats']:
        out['checked_at'] = max(row['checked_at'] for row in rows)
        out['structure']['seat_data_source'] = (
            'Maryland State Board of Elections 2026 county primary results and '
            'Maryland State Archives local Republican central committee roster'
        )
        out['notes'] = (
            'All 24 jurisdictions have a complete elected-seat allocation. Named members '
            'and explicit vacancies follow the Maryland State Archives roster, checked '
            f'{out["checked_at"]}; later membership changes are unverified. '
            'Seat status follows war_map/committee/README.md.'
        )
    rendered = json.dumps(out, indent=1)
    if check_only:
        if not os.path.exists(out_path) or open(out_path).read() != rendered:
            print(f'{st}: committee.json is stale; rebuild without --check')
            return False
    else:
        with open(out_path, 'w') as target:
            target.write(rendered)
    print(f"{st}: {len(rows)} county files, {out['counties_counted']} complete inventories counted; totals {total}")
    return ok


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='fail if an aggregate would change; do not write')
    parser.add_argument('states', nargs='*', help='state abbreviations; default: all states')
    args = parser.parse_args()
    states = args.states or sorted(os.listdir(os.path.join(ROOT, 'states')))
    missing = [s for s in args.states if not os.path.isdir(os.path.join(ROOT, 'states', s))]
    if missing:
        parser.error('unknown state: ' + ', '.join(missing))
    good = all([build(s, args.check) for s in states if os.path.isdir(os.path.join(ROOT, 'states', s))])
    sys.exit(0 if good else 1)
