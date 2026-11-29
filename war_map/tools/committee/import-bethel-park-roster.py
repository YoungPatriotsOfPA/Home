#!/usr/bin/env python3
"""Reconcile a saved live Bethel Park GOP member page with Allegheny seats.

The page lists committee members by ward and district but not by committeeman/
committeewoman office. An existing sex-labeled election winner anchors two
roster pairs; a third pair establishes two filled seats without assigning
either name to a sex-labeled office. Unlisted members are never called vacant.

Usage: python3 -I war_map/tools/committee/import-bethel-park-roster.py [--write]
"""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/allegheny.json'
CAPTURE = ROOT / 'tools/evidence/allegheny-bethel-park-roster-2026-11-28.txt'
URL = 'https://www.bpgop.org/members'
SHA = 'd52728a9f2b5aac01621d3cedf8836d64e67efbab3d8b5cb855283586ff00d05'
CHECKED = '2026-11-28'
EXPECTED_PAIRS = {
    (6, 3): {'Susan Love', 'Joe Papp'},
    (7, 2): {'Lynn Sheahen', 'Rory Smith'},
    (8, 1): {'Walter Donnellan', 'Colleen Jones'},
}


def roster():
    raw = CAPTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('Live-page text changed; review it before importing')
    ward = None
    found = defaultdict(list)
    for line in raw.decode('utf-8').splitlines():
        line = line.replace('\u200b', '').strip()
        match = re.fullmatch(r'WARD (\d+)', line)
        if match:
            ward = int(match.group(1))
        elif 'Committee Member' in line and 'District' in line:
            if ward is None:
                raise ValueError('Member has no ward heading')
            match = re.search(r'District\s+(\d+)', line)
            if not match:
                raise ValueError(f'Member has no district: {line}')
            name = re.split(r'\s+(?:Committee Member|Chairwoman|Treasurer|Asst\. Chair)',
                            line, maxsplit=1)[0].strip()
            found[(ward, int(match.group(1)))].append(name)
    if sum(map(len, found.values())) != 33 or len(found) != 22:
        raise ValueError('Expected 33 named members across 22 ward/district pairs')
    for key, names in EXPECTED_PAIRS.items():
        if set(found[key]) != names or len(names) != 2:
            raise ValueError(f'Changed roster pair in Ward {key[0]} District {key[1]}: {names}')
    return found


def seat(precinct, role):
    matches = [s for s in precinct['seats'] if s['seat'] == role]
    if len(matches) != 1:
        raise ValueError(f'{precinct["name"]}: expected one {role}')
    return matches[0]


def mark_current(target, holder=None):
    if target['status'] not in ('unknown', 'filled'):
        raise ValueError('Do not overwrite a documented empty seat')
    if holder is not None and target.get('holder') not in (None, holder):
        raise ValueError(f'Conflicting holder: {target.get("holder")} vs {holder}')
    target['status'] = 'filled'
    if holder:
        target['holder'] = holder
    target['source_url'] = URL
    target['source_checked_at'] = CHECKED


def identity_words(name):
    return [part for part in re.split(r'\W+', name.casefold())
            if part and part not in ('jr', 'sr')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    members = roster()
    data = json.loads(COUNTY.read_text())
    if data['totals']['seats'] != 2654 or data['totals']['filled'] not in (426, 430):
        raise ValueError('Allegheny totals changed; review before importing')
    precincts = {p['name']: p for p in data['precincts']}
    for key in members:
        name = f'Bethel Park Ward {key[0]} District {key[1]}'
        if name not in precincts:
            raise ValueError(f'Roster district is absent from county inventory: {name}')
    w63 = precincts['Bethel Park Ward 6 District 3']
    if seat(w63, 'Committeewoman').get('holder') != 'Susan Elaine Love':
        raise ValueError('Ward 6 District 3 existing election anchor changed')
    mark_current(seat(w63, 'Committeewoman'))
    mark_current(seat(w63, 'Committeeman'), 'Joe Papp')
    w72 = precincts['Bethel Park Ward 7 District 2']
    if seat(w72, 'Committeeman').get('holder') != 'Rory E. Smith':
        raise ValueError('Ward 7 District 2 existing election anchor changed')
    mark_current(seat(w72, 'Committeeman'))
    mark_current(seat(w72, 'Committeewoman'), 'Lynn Sheahen')
    w81 = precincts['Bethel Park Ward 8 District 1']
    for role in ('Committeeman', 'Committeewoman'):
        target = seat(w81, role)
        if target.get('holder'):
            raise ValueError('Ward 8 District 1 sex assignment must remain unresolved')
        mark_current(target)
    # Confirm older election names against the live roll only when the name
    # matches uniquely within the same ward/district, allowing short first
    # names and omitted middle initials. Keep official election spelling.
    current_named = 0
    for key, names in members.items():
        precinct = precincts[f'Bethel Park Ward {key[0]} District {key[1]}']
        for target in precinct['seats']:
            if not target.get('holder'):
                continue
            words = identity_words(target['holder'])
            exact = [name for name in names if identity_words(name)[0] == words[0]
                     and identity_words(name)[-1] == words[-1]]
            initial = [name for name in names if identity_words(name)[0][0] == words[0][0]
                       and identity_words(name)[-1] == words[-1]]
            matches = exact if len(exact) == 1 else initial
            if len(matches) == 1:
                mark_current(target)
                current_named += 1
    if current_named != 27:
        raise ValueError(f'Expected 27 uniquely matched current names, found {current_named}')
    data['totals']['filled'] = 430
    data['totals']['unknown'] = 1493
    sources = [s for s in data['sources'] if s['url'] == URL]
    source = {'url': URL, 'title': 'Bethel Park Republican Committee live member roll: 33 names by ward and district; offices not sex-labeled',
              'type': 'roster', 'as_of': CHECKED, 'sha256': SHA}
    if sources and sources != [source]:
        raise ValueError('Existing Bethel Park source metadata differs')
    if not sources:
        data['sources'].append(source)
    note = (' Bethel Park live party member roll checked November 28, 2026 lists 33 names in 22 '
            'ward/district pairs. Ward 6 District 3 names Joe Papp and Susan Love; Susan matches '
            'the previously elected Committeewoman, so Joe fills the other position. Ward 7 '
            'District 2 names Rory Smith and Lynn Sheahen; Rory matches the elected Committeeman, '
            'so Lynn fills the other position. Ward 8 District 1 names Walter Donnellan and '
            'Colleen Jones, proving two filled positions without identifying which person holds '
            'the sex-labeled office. Four other precincts have one newly named member whose '
            'sex-labeled office cannot be matched from this page; those seats remain unknown. '
            'Twenty-seven seat holders also match the live roll within their precinct. The '
            'party page is undated and not a complete roster; unlisted names do not prove '
            'vacancies, and other election-result statuses retain their original source dates.')
    data['notes'] = data['notes'].split(' Bethel Park live party member roll checked')[0] + note
    print('Bethel Park: 33 named roster members, 27 current seat-holder matches, four additional filled seats; 2654 county seats, 430 filled, 1493 unknown')
    if args.write:
        COUNTY.write_text(json.dumps(data, indent=2) + '\n')
        print(f'Updated {COUNTY}')


if __name__ == '__main__':
    main()
