#!/usr/bin/env python3
"""Verify/refresh named Dauphin GOP county-committee winners from saved 2026 results.

Input is the complete visible text or saved HTML of the county's "Results by
Race or Precinct" view, https://elections.dauphincounty.gov/Precinct?key=41.
The county's May 29, 2026 official results page is
https://elections.dauphincounty.gov/?key=41. This importer deliberately does
not turn aggregate WRITE-IN1 votes into named winners or current vacancies.
"""

import argparse
from datetime import date, datetime
import html
from html.parser import HTMLParser
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

TARGET = Path(__file__).resolve().parents[2] / 'committee/dauphin.json'
SOURCE = 'https://elections.dauphincounty.gov/Precinct?key=41'
HEADING = re.compile(
    r'(?:\(R\)\s*)?REPUBLICAN\s+COMMITTEE(MAN|WOMAN)\s*-\s*'
    r'(.+?)\s*(?:\(REP\)|\(\s*Vote For\s+1\s*\))', re.I)
ANY_RACE = re.compile(r'(?:DEMOCRATIC|REPUBLICAN)\s+COMMITTEE(?:MAN|WOMAN)\s*-', re.I)
NUMBER = re.compile(r'^\d+$')


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.row_depth = 0
        self.row = []

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row_depth += 1

    def handle_endtag(self, tag):
        if tag == 'tr':
            self.row_depth -= 1
            if self.row_depth == 0:
                self.parts.append(' '.join(self.row))
                self.row = []

    def handle_data(self, data):
        data = data.strip()
        if data:
            (self.row if self.row_depth else self.parts).append(data)


def lines_from_file(path):
    raw = Path(path).read_text(encoding='utf-8')
    if re.search(r'<(?:html|body|div|table|tr|td)\b', raw, re.I):
        parser = VisibleText()
        parser.feed(raw)
        raw = '\n'.join(parser.parts)
    raw = html.unescape(raw).replace('\xa0', ' ')
    return [re.sub(r'^L\d+:\s*', '', line).strip() for line in raw.splitlines() if line.strip()]


def candidate_vote(lines, index):
    """Read the named row in either compact or split-column page text."""
    row = lines[index]
    match = re.search(r'\bREP\s*\.\s*(.*)', row)
    assert match
    detail = match.group(1).strip()
    if not detail and index + 1 < len(lines):
        detail = lines[index + 1]
        index += 1
    same_line = re.match(r'^(.+?)\s+(\d+)\s+(?:\d+(?:\.\d+)?)(?:\s|%|$)', detail)
    if same_line:
        return same_line.group(1).strip(), int(same_line.group(2))
    for next_line in lines[index + 1:index + 4]:
        if NUMBER.fullmatch(next_line):
            return detail, int(next_line)
    raise ValueError(f'Candidate vote count missing near {row!r}')


def parse_results(lines):
    joined = '\n'.join(lines)
    assert '2026 Primary Election Results' in joined and 'May 19, 2026' in joined, 'Wrong election or incomplete header'
    contests = {}
    current = None
    for index, line in enumerate(lines):
        heading = HEADING.search(line)
        if heading:
            key = (re.sub(r'\s+', ' ', heading.group(2)).strip().upper(),
                   'Committeeman' if heading.group(1).upper() == 'MAN' else 'Committeewoman')
            assert key not in contests, f'Duplicate contest: {key}'
            current = key
            contests[key] = {'candidates': [], 'write_ins': None}
            continue
        if ANY_RACE.search(line):
            current = None
            continue
        if current is None or not re.search(r'\bREP\s*\.', line):
            continue
        name, votes = candidate_vote(lines, index)
        if name.startswith('WRITE-IN'):
            assert contests[current]['write_ins'] is None, f'Duplicate write-in row: {current}'
            contests[current]['write_ins'] = votes
        else:
            contests[current]['candidates'].append((name, votes))
    assert len(contests) == 316, f'Expected 316 Republican precinct contests; found {len(contests)}'
    assert all(v['write_ins'] is not None for v in contests.values()), 'Missing write-in total'
    return contests


def reconcile(doc, contests, checked_at):
    assert doc['county'] == 'Dauphin' and len(doc['precincts']) == 158
    assert doc['totals'] == {'precincts': 158, 'seats': 316, 'filled': 114,
                             'empty': 21, 'empty_no_filer': 0, 'unknown': 181}, 'Review changed seat inventory first'
    seen = set()
    named = 0
    for precinct in doc['precincts']:
        for seat in precinct['seats']:
            key = (precinct['name'].upper(), seat['seat'])
            assert key in contests, f'Missing county contest: {key}'
            seen.add(key)
            result = contests[key]
            candidates = sorted(result['candidates'], key=lambda row: row[1], reverse=True)
            write_ins = result['write_ins']
            if seat['status'] == 'filled':
                assert candidates and candidates[0][1] > 0, f'No named ballot winner: {key}'
                assert len(candidates) == 1 or candidates[0][1] > candidates[1][1], f'Tied ballot candidates: {key}'
                # An aggregate write-in total above the top named candidate's vote
                # cannot prove which individual won; require separate certification.
                assert candidates[0][1] > write_ins, f'Write-ins may outrank named candidate: {key}'
                winner = candidates[0][0]
                assert seat.get('holder', winner) == winner, f'Existing name conflicts: {key}'
                seat['holder'] = winner
                seat['source_url'] = SOURCE
                seat['source_checked_at'] = checked_at
                named += 1
            elif seat['status'] == 'empty':
                assert not candidates and write_ins == 0, f'Empty-seat result changed: {key}'
            else:
                assert seat['status'] == 'unknown' and not candidates and write_ins > 0, f'Unknown-seat result changed: {key}'
    assert seen == set(contests), f'{len(set(contests) - seen)} unmatched county contests'
    assert named == 114
    if not any(source['url'] == SOURCE for source in doc['sources']):
        doc['sources'].append({'url': SOURCE,
                               'title': 'Dauphin County 2026 primary results by race/precinct, named Republican committee ballot candidates and vote totals',
                               'type': 'results', 'as_of': '2026-05-29'})
    doc['checked_at'] = checked_at
    return named


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('saved_results', help='Complete saved HTML or visible text from official county precinct results page')
    parser.add_argument('--checked-at', required=True, help='Date the official source was checked, YYYY-MM-DD')
    parser.add_argument('--write', action='store_true', help='Write verified winner names into dauphin.json')
    args = parser.parse_args()
    try:
        checked = date.fromisoformat(args.checked_at)
    except ValueError:
        parser.error('--checked-at must be a real ISO calendar date (YYYY-MM-DD)')
    if checked.isoformat() != args.checked_at:
        parser.error('--checked-at must use exact YYYY-MM-DD form')
    today = datetime.now(ZoneInfo('America/New_York')).date()
    if checked > today:
        parser.error(f'--checked-at cannot be later than the current Eastern date ({today})')
    try:
        doc = json.loads(TARGET.read_text())
        count = reconcile(doc, parse_results(lines_from_file(args.saved_results)), args.checked_at)
    except (AssertionError, ValueError, OSError) as exc:
        raise SystemExit(f'Dauphin import stopped: {exc}') from None
    if args.write:
        TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + '\n')
    print(f'Dauphin: verified {count} named ballot winners in 316 contests / 158 precincts; '
          f'write-in-only seats unchanged; {"wrote" if args.write else "dry run"}')


if __name__ == '__main__':
    main()
