"""Build Idaho records from the 2026 official enacted index and named floor journals."""

import argparse
from collections import defaultdict
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata

SITE = 'https://legislature.idaho.gov'
INDEX = SITE + '/sessioninfo/2026/law/'
JOURNALS = SITE + '/wp-content/uploads/sessioninfo/2026/journals/'
SELECTED = ('S 1240', 'H 562', 'S 1297', 'H 929', 'S 1356')
GROUPS = (('AYES', 'Yea'), ('NAYS', 'Nay'), ('Absent(?: and excused)?', 'Absent'))
SPECIAL = {
    'Crane(12)': 'Jaron Crane', 'Crane(13)': 'Brent Crane',
    'Tanner(13)': 'Steve Tanner', 'Tanner(14)': 'Josh Tanner',
    'Mr. Speaker': 'Mike Moyle', 'Vander Woude': 'John Vander Woude',
}
HEADER = re.compile(r'^.*(?:HOUSE|SENATE) JOURNAL.*$', re.M)
DATE = re.compile(r'(January|February|March|April) (\d{1,2}), 2026')


def norm(value):
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', value.lower())


def bills(cache):
    result = {}
    for row in re.findall(r'<tr valign="top">(.*?)</tr>', (cache / 'enacted.html').read_text(), re.S):
        columns = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        if len(columns) != 5:
            continue
        vals = [' '.join(unescape(re.sub(r'<[^>]+>', ' ', col)).split()) for col in columns]
        chapter, label, title, signed, effective = vals
        bill = ' '.join(label.split()[:2])
        if bill not in SELECTED:
            continue
        url = re.search(r'href="([^"]+)"', columns[1])[1]
        result[bill] = {
            'id': bill, 'title': title, 'url': SITE + url, 'source_url': INDEX,
            'status': 'Signed as Chapter ' + chapter + '. Effective ' + effective + '.',
            'action_date': datetime.strptime(signed, '%m/%d/%y').date().isoformat(),
        }
    if set(result) != set(SELECTED):
        raise ValueError('Missing enacted watch item')
    return result


def parse_groups(block):
    clean = HEADER.sub('', block.replace('\f', '\n'))
    # Groups end at the next recorded choice, pair annotation, or total marker.
    section = re.compile(r'(?im)^\s*(AYES|NAYS|Absent(?: and excused)?)\s*[–—-]\s*'
                         r'(.*?)(?=^\s*(?:AYES|NAYS|Absent(?: and excused)?)\s*[–—-]|\Z)', re.S)
    parsed = {}
    for group, body in section.findall(clean):
        total = re.search(r'\bTotal\s*-\s*(\d+)', body)
        names = body[:total.start()] if total else re.split(r'\bNone\.', body)[0]
        if not total or names.strip().startswith('None.'):
            if not body.strip().startswith('None.'):
                raise ValueError(f'No published total for {group}: {body[:70]}')
            labels = []
        else:
            labels = [re.sub(r'\s+', ' ', value).strip(' .\n') for value in names.split(',') if value.strip(' .\n')]
            if len(labels) != int(total[1]):
                raise ValueError(f'{group} tally mismatch: {labels}')
        choice = 'Yea' if group == 'AYES' else 'Nay' if group == 'NAYS' else 'Absent'
        parsed[choice] = labels
    for key in ('Yea', 'Nay', 'Absent'):
        parsed.setdefault(key, [])
    return parsed


def matches(label, index):
    if label in SPECIAL:
        return index.get(norm(SPECIAL[label]), [])
    # The journal can name an acting legislator in one member’s seat. Preserve
    # those labels in the official PDF and avoid treating them as that member.
    parens = re.fullmatch(r'(.+?)\s*\(([^)]+)\)', label)
    if parens:
        if norm(parens[1]) != norm(parens[2]):
            return []
        label = parens[1].strip()
    return index.get(norm(label), [])


def votes(cache, raw_roster, watch):
    result = []
    for file, chamber in [('h', 'lower'), ('s', 'upper')]:
        pages = (cache / (file+'-raw.txt')).read_text().split('\f')
        text = '\f'.join(pages)
        index = defaultdict(list)
        for member in raw_roster:
            if member['chamber'] != chamber:
                continue
            name = member['name']
            for term in {name, name.split()[-1], 'Den Hartog' if name.endswith('Den Hartog') else name}:
                index[norm(term)].append(member['id'])
        for bill in SELECTED:
            if chamber == 'lower':
                q = re.compile(r'The question being, "Shall '+re.escape(bill)+r'(?:, as amended,)? pass\?"\s*'
                               r'Roll call resulted as follows:\s*(AYES[\s\S]+?)(?=Whereupon the Speaker declared)')
            else:
                q = re.compile(r'\b'+re.escape(bill)+r'(?:, (?:as amended|having been held),)? was read the third time at\s+length, section\b'
                               r'(?:(?!Roll call resulted)[\s\S]){0,580}Roll call resulted as follows:\s*'
                               r'(AYES(?:(?!Whereupon)[\s\S])+?)Whereupon the President declared '+re.escape(bill))
            hits = list(q.finditer(text))
            if len(hits) != 1:
                raise ValueError(f'Expected one {chamber} passage for {bill}, got {len(hits)}')
            hit = hits[0]
            groups = parse_groups(hit[1])
            seats = 70 if chamber == 'lower' else 35
            if sum(map(len, groups.values())) != seats:
                raise ValueError(f'{chamber} {bill} choice groups do not sum to {seats}')
            page = text[:hit.start(1)].count('\f')+1
            stamp = DATE.search(pages[page-1].splitlines()[0])
            date = datetime.strptime(stamp[0], '%B %d, %Y').date().isoformat()
            named, unmapped = {}, []
            for vote, labels in groups.items():
                for label in labels:
                    candidate = matches(label, index)
                    if len(candidate) == 1 and candidate[0] not in named:
                        named[candidate[0]] = vote
                    else:
                        unmapped.append(label)
            result.append({
                'id': f'id-{chamber}-{bill.lower().replace(" ", "")}',
                'title': bill + ' · ' + watch[bill]['title'] + ' · Third reading passage',
                'chamber': chamber, 'date': date,
                'url': JOURNALS + file + 'final.pdf#page=' + str(page),
                'bill_url': watch[bill]['url'], 'choices': named,
                'official_tally': {choice: len(group) for choice, group in groups.items()},
                'unmatched_vote_labels': unmapped,
            })
    return sorted(result, key=lambda item: item['date'], reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--roster', type=Path, required=True)
    parser.add_argument('--checked-at', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    watch = bills(args.cache)
    floor = votes(args.cache, json.loads(args.roster.read_text())['people'], watch)
    records = {
        'checked_at': args.checked_at,
        'bill_note': 'These enacted measures have upcoming effective dates in the official Idaho 2026 index.',
        'bills': list(watch.values()), 'votes': floor,
        'sources': [
            {'label': '2026 enacted legislation and effective dates', 'url': INDEX},
            {'label': '2026 House journal', 'url': JOURNALS + 'hfinal.pdf'},
            {'label': '2026 Senate journal', 'url': JOURNALS + 'sfinal.pdf'},
        ],
    }
    args.output.write_text(json.dumps(records, ensure_ascii=False, indent=2)+'\n')
    print(len(watch), len(floor), sum(len(item['choices']) for item in floor))
    for item in floor:
        print(item['id'], item['date'], item['official_tally'], item['unmatched_vote_labels'])


if __name__ == '__main__':
    main()
