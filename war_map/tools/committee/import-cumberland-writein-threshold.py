#!/usr/bin/env python3
"""Check Cumberland GOP's own 2026 committee write-in election minimum.

Save the official 2026 Republican result book, the county's 2026 petition
instructions, and the Cumberland GOP bylaws. Run this script with those three
PDFs, then add --write after review. A missing election winner does not prove
that the party has not since appointed someone to the seat.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / 'committee/cumberland.json'
RESULT_URL = ('https://records.ccpa.net/Weblink_Public/ElectronicFile.aspx?'
              'docid=1897331&dbid=7&repo=County-of-Cumberland-8')
GUIDE_URL = ('https://www.cumberlandcountypa.gov/DocumentCenter/View/52876/'
             'Nomination-Petition-Instructions?bidId=')
BYLAWS_URL = 'https://gopccpa.org/wp-content/uploads/2024/09/2022-02-08_ccrc_bylaws.pdf'
RESULT_SHA = '4113f60e52424bf1c4ba2c62dc8d3bbdf3e9f3f2015d2b94f9399149190d617d'
GUIDE_SHA = 'a31926dd629984aad5ba9bd8209e0deb65879bcd0f277ebafeead1c95ebdec0b'
BYLAWS_SHA = 'f3a6b2028067e371f012660b5754aba676743535c1ab936dddcc8c824860bba7'
CHECKED = '2026-11-28'
HEAD = re.compile(r'^ REP (COMMITTEEMAN|COMMITTEEWOMAN) - 4 YEAR TERM (.+)$', re.M)
WRITEINS = re.compile(r'^Write-In Totals\s+(\d+)\s+', re.M)
NAMED = re.compile(r'^([A-Z][A-Z .\'’\-]+?)\s{2,}(\d+)\s+', re.M)


def pdf_text(path, expected_hash):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError(f'{path}: source PDF changed; review before refreshing')
    return subprocess.check_output(['pdftotext', '-layout', str(path), '-']).decode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('guide', type=Path)
    parser.add_argument('bylaws', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    report = pdf_text(args.results, RESULT_SHA)
    guide = pdf_text(args.guide, GUIDE_SHA)
    bylaws = pdf_text(args.bylaws, BYLAWS_SHA)
    if ('Result Book Summary - Republican' not in report or
        '06/16/2026' not in report or 'May 19, 2026' not in report):
        raise ValueError('Official Cumberland result-book heading changed')
    if not re.search(r'Committeeman/woman/person\s+10\s+NONE', guide):
        raise ValueError('Cumberland 2026 committee petition minimum changed')
    rule = ('to be duly elected by write-in votes, that member must receive at least as'
            ' many write in votes as the required number of signatures on a valid election'
            ' petition for the same office.')
    if rule not in ' '.join(bylaws.split()):
        raise ValueError('Cumberland GOP write-in election rule changed')

    heads = list(HEAD.finditer(report))
    if len(heads) != 236:
        raise ValueError(f'Expected 236 committee contests; got {len(heads)}')
    contests = {}
    for i, head in enumerate(heads):
        body = report[head.end():heads[i + 1].start() if i + 1 < len(heads) else len(report)]
        key = (head.group(2), 'Committeeman' if head.group(1) == 'COMMITTEEMAN' else 'Committeewoman')
        votes = WRITEINS.findall(body)
        if key in contests or len(votes) != 1 or 'Vote For 1' not in body:
            raise ValueError(f'{key}: duplicate, missing vote total, or changed contest')
        named = [name for name, _ in NAMED.findall(body.split('Write-In Totals', 1)[0])
                 if name not in ('TOTAL', 'VOTE')]
        contests[key] = (int(votes[0]), named)

    county = json.loads(COUNTY.read_text())
    seats = {(p['name'], seat['seat']): seat
             for p in county['precincts'] for seat in p['seats']}
    if (county['county'] != 'Cumberland' or county['as_of'] != '2026-06-16' or
        len(county['precincts']) != 118 or set(seats) != set(contests)):
        raise ValueError('Cumberland seat inventory differs from official contests')
    converted = 0
    for key, (writeins, named) in contests.items():
        seat = seats[key]
        if seat['status'] == 'unknown' and writeins < 10:
            if named:
                raise ValueError(f'{key}: named ballot candidate needs manual review')
            seat.update(status='empty', source_url=RESULT_URL, source_checked_at=CHECKED)
            converted += 1
    if converted not in (0, 87):
        raise ValueError(f'Expected 87 first-pass or zero repeat conversions; got {converted}')
    county['totals']['empty'] += converted
    county['totals']['unknown'] -= converted
    if county['totals'] != {'precincts': 118, 'seats': 236, 'filled': 123,
                            'empty': 94, 'empty_no_filer': 0, 'unknown': 19}:
        raise ValueError(f'Unexpected Cumberland totals: {county["totals"]}')
    for source in (
        {'url': GUIDE_URL, 'title': 'Cumberland County 2026 nomination-petition instructions: ten signatures for committee offices',
         'type': 'rules', 'as_of': CHECKED, 'sha256': GUIDE_SHA},
        {'url': BYLAWS_URL, 'title': 'Cumberland GOP bylaws Rule 1 §3: write-in members need the petition-signature number of votes',
         'type': 'rules', 'as_of': '2022-02-08', 'sha256': BYLAWS_SHA},
    ):
        county['sources'] = [s for s in county['sources'] if s['url'] != source['url']] + [source]
    note = (' The Cumberland GOP’s published bylaws require a write-in member to '
            'receive at least as many votes as the valid nomination-petition signature '
            'requirement; the county’s 2026 instructions set that at ten. In 87 '
            'sex-specific 2026 contests with no named ballot candidate and fewer '
            'than ten total write-in votes, no write-in member was duly elected '
            'under that county rule. These positions were unfilled at the June 16 '
            'official result date. Later appointments and the remaining 19 unknown '
            'seats are not resolved by these sources. This rule is specific to '
            'Cumberland and is not presumed for other counties.')
    if note not in county['notes']:
        county['notes'] += note
    if args.write:
        COUNTY.write_text(json.dumps(county, indent=2, ensure_ascii=False) + '\n')
    elif json.loads(COUNTY.read_text()) != county:
        if converted:
            print(f'Cumberland: would convert {converted} unknown seats to election-date empty')
            return
        raise ValueError('Stored Cumberland record differs from source reconciliation')
    print(f'Cumberland: {converted} conversions; 123 filled, 94 empty, 19 unknown')


if __name__ == '__main__':
    main()
