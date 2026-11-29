#!/usr/bin/env python3
"""Classify Lancaster 2026 committee seats below the write-in vote threshold.

Inputs, in order: county official detailed results PDF, county 2026 nomination
petition packet PDF, and the county GOP's 2017 rules PDF. Each is hash-pinned.
The rule requires a write-in committee winner to receive at least the petition
signature minimum; the county packet sets Republican Party Seat at 10. A race
with fewer than 10 total votes and no filed candidate therefore had no elected
winner on May 19, 2026. Later party appointments are outside these sources.

Without --write this is a read-only check; --write updates lancaster.json.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/lancaster.json'
RESULTS_URL = ('https://electionresults.lancastercountypa.gov/cdn/results/'
               '01000000-0c90-bed5-2b89-08dc580b8c0e/'
               'Detailed%20Results_2b17c9e4-4bdc-46c9-8fac-fd472d371665.PDF')
RESULTS_SHA = 'd882b88083c5b8271cdf7dda51b1b2c5795d9979962fed39192bda2d3aaa54f3'
PETITION_URL = 'https://www.co.lancaster.pa.us/DocumentCenter/View/19895/2026-Nomination-Petition-Instructions-and-documents'
PETITION_SHA = '52cc6bee0c1c887c1a448e03091671feb8c1ac518f2de2ab4d7dfff7f1576745'
RULES_URL = 'https://lancasterrepublicans.com/wp-content/uploads/2016/10/RCLC-Rules-as-Adopted-2-14-17.pdf'
RULES_SHA = '94b42ad2cabe1c8344bbc222a134f2aed1a6bb3cb911fc2da60d0d35be3414ff'
CURRENT_RULES_URL = 'https://lancasterrepublicans.com/about/rclc-bylaws/'
HEADER = re.compile(r'^\s*REPUBLICAN COMMITTEE(MAN|WOMAN) (.+)$', re.M)
TOTAL = re.compile(r'^Total Votes Cast\s+([\d,]+)', re.M)


def pdf_text(path, digest):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != digest:
        raise ValueError(f'{path}: SHA-256 changed: {actual}')
    return subprocess.run(['pdftotext', '-layout', str(path), '-'],
                          check=True, capture_output=True, text=True).stdout


def contest_totals(report, county_names):
    headings = list(HEADER.finditer(report))
    by_seat = defaultdict(int)
    choices_by_seat = defaultdict(list)
    seen = Counter()
    aliases = set()
    for i, heading in enumerate(headings):
        gender = heading.group(1)
        name = heading.group(2).strip()
        if name not in county_names:
            if gender != 'WOMAN' or name + ' District' not in county_names:
                raise ValueError(f'Unexpected contest precinct: {name}')
            aliases.add(name)
            name += ' District'
        block = report[heading.end():headings[i + 1].start() if i + 1 < len(headings) else len(report)]
        if not re.match(r'\s*(?:District\s+)?Vote For 1\b', block):
            raise ValueError(f'Unexpected vote limit in {name} {gender}')
        match = TOTAL.search(block)
        if not match:
            raise ValueError(f'No vote total in {name} {gender}')
        seat = 'Committeeman' if gender == 'MAN' else 'Committeewoman'
        key = (name, seat)
        # Lancaster City 7-8 has two distinct reporting sections, CV and LS;
        # combine their votes for its one committee precinct.
        by_seat[key] += int(match.group(1).replace(',', ''))
        choices_by_seat[key].extend(
            (row.group(1).strip(), int(row.group(2).replace(',', '')))
            for row in re.finditer(r'^\s*(.*?)\s{2,}([\d,]+)\s*$', block[:match.start()], re.M)
            if row.group(1).strip() != 'TOTAL'
        )
        seen[key] += 1
    if len(headings) != 482 or len(by_seat) != 480:
        raise ValueError(f'Unexpected contest coverage: {len(headings)} sections, {len(by_seat)} seats')
    duplicated = {key for key, count in seen.items() if count == 2}
    if Counter(seen.values()) != {1: 478, 2: 2} or duplicated != {
        ('LANCASTER CITY 7-8', 'Committeeman'),
        ('LANCASTER CITY 7-8', 'Committeewoman'),
    }:
        raise ValueError(f'Unexpected duplicated reporting sections: {duplicated}')
    if len(aliases) != 5:
        raise ValueError(f'Unexpected committee title aliases: {aliases}')
    return by_seat, choices_by_seat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results_pdf', type=Path)
    parser.add_argument('petition_pdf', type=Path)
    parser.add_argument('rules_pdf', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    report = pdf_text(args.results_pdf, RESULTS_SHA)
    petition = pdf_text(args.petition_pdf, PETITION_SHA)
    rules = pdf_text(args.rules_pdf, RULES_SHA)
    if not re.search(r'Republican Party Seat\s+10\s+\$0', petition):
        raise ValueError('2026 petition packet does not establish the ten-signature party-seat minimum')
    rule = ('A County Committee member elected via write-in votes must receive at least as many votes '
            'as the minimum number of signatures required on a nomination petition for such office.')
    if rule not in ' '.join(rules.split()):
        raise ValueError('Pre-2026 bylaws do not establish the write-in qualification rule')
    county = json.loads(COUNTY.read_text())
    if county['county'] != 'Lancaster' or len(county['precincts']) != 240:
        raise ValueError('Lancaster precinct inventory changed')
    names = {p['name'] for p in county['precincts']}
    totals, choices = contest_totals(report, names)
    low_vote = set()
    changed = 0
    for precinct in county['precincts']:
        for seat in precinct['seats']:
            key = (precinct['name'], seat['seat'])
            votes = totals[key]
            if seat['status'] in ('unknown', 'empty') and 0 < votes < 10:
                rows = choices[key]
                if not rows or {label for label, _ in rows} - {'Write-In', 'SCATTERED'}:
                    raise ValueError(f'Filed or unidentified candidate in low-vote contest: {key}: {rows}')
                if sum(count for _, count in rows) != votes:
                    raise ValueError(f'Low-vote contest rows do not sum: {key}: {rows}, {votes}')
                low_vote.add(key)
                if seat['status'] == 'unknown':
                    if seat.get('holder'):
                        raise ValueError(f'Holder on unverified seat: {key}')
                    seat['status'] = 'empty'
                    changed += 1
    if len(low_vote) != 91 or changed not in (0, 91):
        raise ValueError(f'Unexpected low-vote qualifying set: {len(low_vote)}, {changed} changed')
    filled = sum(s['status'] == 'filled' for p in county['precincts'] for s in p['seats'])
    empty = sum(s['status'] == 'empty' for p in county['precincts'] for s in p['seats'])
    unknown = sum(s['status'] == 'unknown' for p in county['precincts'] for s in p['seats'])
    if (filled, empty, unknown) != (318, 128, 34):
        raise ValueError(f'Unexpected final Lancaster totals: {(filled, empty, unknown)}')
    if not args.write:
        print(f'Lancaster: 91 write-in-only seats below ten votes, {changed} to classify; '
              '318 filled, 128 empty at election, 34 unknown')
        return
    county['totals'].update({'filled': filled, 'empty': empty, 'unknown': unknown})
    county['checked_at'] = '2026-11-28'
    county['sources'] = [s for s in county['sources'] if s['url'] not in (PETITION_URL, RULES_URL, CURRENT_RULES_URL)]
    county['sources'].extend([
        {'url': PETITION_URL, 'title': 'Lancaster County 2026 nomination petition packet: Republican Party Seat requires ten valid signatures',
         'type': 'rules', 'as_of': '2026-11-28', 'sha256': PETITION_SHA},
        {'url': RULES_URL, 'title': 'Republican Committee of Lancaster County 2017 bylaws, Article I §1(B): write-in member vote minimum equals petition signature minimum',
         'type': 'rules', 'as_of': '2017-02-14', 'sha256': RULES_SHA},
        {'url': CURRENT_RULES_URL, 'title': 'Current Lancaster County Republican Committee bylaws retain the write-in vote minimum (checked 2026-11-28)',
         'type': 'rules', 'as_of': '2026-11-28'},
    ])
    note = (' The party bylaws, also present in the 2017 edition, require write-in committee '
            'members to receive at least the nomination-petition signature minimum; the '
            'county 2026 petition packet sets this at ten for a Republican Party Seat. '
            'In 91 previously unknown contests with no filed candidate, the certified '
            'report has one to nine total votes, so no write-in could qualify. Those '
            'seats are empty at the 2026 election date; appointments since then are '
            'unverified. The other 34 unresolved write-in seats remain unknown.')
    if note not in county['notes']:
        county['notes'] += note
    COUNTY.write_text(json.dumps(county, indent=2) + '\n')
    print(f'Wrote Lancaster: 91 source-date vacancies; 318 filled, 128 empty, 34 unknown')


if __name__ == '__main__':
    main()
