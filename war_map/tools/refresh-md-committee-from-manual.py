#!/usr/bin/env python3
"""Refresh Maryland Republican central committee membership from the State Archives.

Usage:
  python3 war_map/tools/refresh-md-committee-from-manual.py --checked-at YYYY-MM-DD --source-as-of YYYY-MM-DD
  python3 war_map/tools/refresh-md-committee-from-manual.py --checked-at YYYY-MM-DD --source-as-of YYYY-MM-DD --write

The default source is the live Maryland Manual page. If network access is restricted,
pass --input PATH to a saved HTML page or a plain-text copy of that same official page.
Use --source-as-of only for the date printed on the source page, not the check date.
The script checks all 24 jurisdictions, all district labels, and every seat count before
writing any county file. Rebuild the aggregate afterward with build-state-committee.py md.
"""
import argparse
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://www.msa.maryland.gov/msa/mdmanual/40party/html/repl.html'
HEADER = re.compile(r'^(?:##\s*)?(.+?) REPUBLICAN CENTRAL COMMITTEE$')
DISTRICT = re.compile(r'^(Councilmanic |Legislative )?Dist\. |^At Large:')


class TextLines(HTMLParser):
    """Keep the source's paragraph and line-break boundaries."""
    def __init__(self):
        super().__init__()
        self.parts, self.lines = [], []

    def flush(self):
        line = ' '.join(''.join(self.parts).split())
        if line:
            self.lines.append(line)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {'br', 'p', 'h1', 'h2', 'h3', 'h4', 'li'}:
            self.flush()

    def handle_endtag(self, tag):
        if tag in {'p', 'h1', 'h2', 'h3', 'h4', 'li'}:
            self.flush()

    def handle_data(self, data):
        self.parts.append(data)


def source_lines(raw):
    if '<html' in raw.lower() or '<body' in raw.lower():
        parser = TextLines()
        parser.feed(raw)
        parser.flush()
        return parser.lines
    return [re.sub(r'^L\d+(?:@P\d+)?:\s*', '', line).strip()
            for line in raw.splitlines() if line.strip()]


def names_and_vacancies(raw):
    text = raw.replace('Terms expire 2030.', '').strip().strip('.')
    vacancies = 0
    for word, number in [('one', 1), ('two', 2), ('three', 3),
                         ('four', 4), ('five', 5)]:
        pattern = r'\b' + word + r' vacanc(?:y|ies)\b'
        if re.search(pattern, text, re.I):
            vacancies += number
            text = re.sub(pattern, '', text, flags=re.I)
    names = [part.strip(' .;') for part in text.split(';') if part.strip(' .;')]
    return names, vacancies


def assignments(section, seats):
    chair_line = next((line for line in section
                       if ', Chair' in line or line.startswith('Vacancy Chair')), None)
    chair = None if not chair_line or chair_line.lower().startswith('vacancy') \
        else chair_line.split(', Chair')[0].rstrip(';')
    district_lines = [line for line in section if DISTRICT.match(line)]
    if district_lines:
        rows = []
        for line in district_lines:
            district, content = line.split(':', 1)
            unit = (district.replace('Councilmanic ', '').replace('Legislative ', '')
                    .replace('Dist. ', 'District ').replace('At Large', 'At large'))
            names, vacant = names_and_vacancies(content)
            rows.append((unit, names, vacant))
        return chair, rows
    roster = next((line for line in section
                   if 'Terms expire 2030.' in line and not line.startswith('Terms')), None)
    if not roster:
        raise ValueError('no 2030 membership roster line')
    names, vacant = names_and_vacancies(roster)
    # The chair is sometimes listed separately from the other countywide members.
    # Washington County instead has a non-seat chair plus all nine elected members.
    if len(names) + vacant == seats - 1 and chair and chair not in names:
        names.insert(0, chair)
    return chair, [('Countywide', names, vacant)]


def refresh(raw, checked, source_as_of, write):
    lines = source_lines(raw)
    headers = [(i, match.group(1)) for i, line in enumerate(lines)
               if (match := HEADER.match(line))]
    paths = {json.loads(path.read_text())['county'].upper(): path
             for path in (ROOT / 'states/md/committee').glob('*.json')}
    paths["ST. MARY'S COUNTY"] = paths.pop("SAINT MARY'S COUNTY")
    if len(headers) != 24 or set(name for _, name in headers) != set(paths):
        raise ValueError('source must contain exactly the 24 Maryland jurisdictions')
    staged = []
    for index, (start, county) in enumerate(headers):
        end = headers[index + 1][0] if index + 1 < len(headers) else len(lines)
        path = paths[county]
        data = json.loads(path.read_text())
        chair, rows = assignments(lines[start + 1:end], data['totals']['seats'])
        units = {unit['name']: unit for unit in data['precincts']}
        if set(units) != {name for name, _, _ in rows}:
            raise ValueError(f'{county}: district labels differ from source')
        for unit_name, names, vacant in rows:
            if len(names) + vacant != len(units[unit_name]['seats']):
                raise ValueError(f'{county}/{unit_name}: roster and seat counts differ')
            if len(names) != len(set(names)):
                raise ValueError(f'{county}/{unit_name}: duplicate roster names')
        if not any(item['url'] == SOURCE for item in data['sources']):
            data['sources'].append({
                'url': SOURCE,
                'title': 'Maryland State Archives, Maryland Manual On-Line: Republican local central committee members and vacancies',
                'type': 'roster',
                'as_of': source_as_of,
            })
        else:
            for item in data['sources']:
                if item['url'] == SOURCE:
                    item['as_of'] = source_as_of
        if chair:
            data['verified_leadership'] = [{
                'role': 'Chair', 'name': chair, 'source_url': SOURCE,
                'checked_at': checked,
            }]
        else:
            data.pop('verified_leadership', None)
        for unit_name, names, _ in rows:
            for position, seat in enumerate(units[unit_name]['seats']):
                if position < len(names):
                    seat['status'] = 'filled'
                    seat['holder'] = names[position]
                else:
                    seat['status'] = 'empty'
                    seat.pop('holder', None)
                seat['source_url'] = SOURCE
                seat['source_checked_at'] = checked
        for status in ('filled', 'empty', 'empty_no_filer', 'unknown'):
            data['totals'][status] = sum(
                seat['status'] == status
                for unit in data['precincts'] for seat in unit['seats'])
        data['checked_at'] = checked
        data['as_of'] = source_as_of
        data['method'] = 'roster'
        data['coverage_note'] = (
            'Full elected-seat allocation with named members and explicitly listed '
            f'vacancies from the Maryland State Archives roster, checked {checked}. '
            'Later membership changes are not verified.')
        data['notes'] = (
            'Maryland State Board of Elections 2026 primary results establish the '
            'elected-seat allocation. The Maryland State Archives local Republican '
            'central committee page lists members, district assignments where '
            f'applicable, and explicit vacancies; checked {checked}. Only named '
            'members are counted as filled and only explicit vacancies as empty. '
            'The named chair is leadership, not an added seat. Listed units are '
            'central committee constituencies, not presidential-map precincts.')
        staged.append((path, data))
    print(f'Validated {len(staged)} county/city rosters; '
          f'{sum(d["totals"]["filled"] for _, d in staged)} named members; '
          f'{sum(d["totals"]["empty"] for _, d in staged)} explicit vacancies')
    if write:
        for path, data in staged:
            path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n')
        print('Wrote county files. Run build-state-committee.py md.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, help='saved official HTML or plain-text page')
    parser.add_argument('--checked-at', required=True, help='date source was checked (YYYY-MM-DD)')
    parser.add_argument('--source-as-of', required=True,
                        help='date printed on source page (YYYY-MM-DD)')
    parser.add_argument('--write', action='store_true', help='apply only after full validation')
    args = parser.parse_args()
    date.fromisoformat(args.checked_at)
    date.fromisoformat(args.source_as_of)
    if args.input:
        raw = args.input.read_text()
    else:
        request = Request(SOURCE, headers={'User-Agent': 'WarMapCommitteeRefresh/1.0'})
        with urlopen(request, timeout=30) as response:
            raw = response.read().decode('utf-8', 'replace')
    refresh(raw, args.checked_at, args.source_as_of, args.write)


if __name__ == '__main__':
    main()
