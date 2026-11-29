#!/usr/bin/env python3
"""Check Tennessee county party CEC roster snapshots against map data.

From the repository root, download each cited page, then run:

  python3 -I war_map/tools/verify-tennessee-cec-rosters.py \
    /path/to/rutherford.html /path/to/cumberland.html \
    /path/to/washington.html /path/to/washington-bylaws.pdf \
    [/path/to/gibson.html /path/to/gibson-bylaws.pdf \
    [/path/to/williamson-bylaws.pdf /path/to/williamson-notice.pdf \
    /path/to/state-sec.html [/path/to/sumner-notice.pdf \
    /path/to/state-sec.html [/path/to/fentress.html]]]]

If a snapshot or role changes, review the live party page and county bylaws before
updating the seat data. A listed role is not proof that the entire CEC is listed.
"""
import hashlib
import json
import re
import sys
import subprocess
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ROSTERS = (
    ('rutherford-county', 'b895a7a2acb3a5a12b17af360a33b1acc212b7265814cd6911f174202c1232c6', (
        ('Daniel Gammon', 'Chairman'), ('Kathy Richardson', 'Vice Chairman'),
        ('Dixie Phillips', 'Secretary'), ('Lagene Lee', 'Vice Secretary'),
        ('Ross Bradley', 'Treasurer'), ('Donna Barrett', 'Vice Treasurer'),
        ('Dewayne Sadler', '13th District Director at Large'),
        ('Parker Molitor', '34th District Director at Large'),
        ('Matt Herriman', '37th District Director at Large'),
        ('Chris Philips', '48th District Director at Large'),
        ('Eric Brown', '49th District Director at Large'),
        ('Karen Hudson', "Woman's President"),
        ('Dray Curtis', 'Young Republican Chairman'),
        ('Jim Sandman', 'State Executive Committeeman 13'),
        ('Myra Simons', 'State Executive Committeewoman 13'),
        ('Tom Floyd', 'State Executive Committeeman 14'),
        ('Lynne Davis', 'State Executive Committeemwoman 14'),
        ('Austin Maxwell', 'Immediate Past Chairman'),
    )),
    ('cumberland-county', 'e7d6e9f4ae47442c3b73ff324702a8351938c3bd10d2100e3ede1d774553f512', (
        ('Linda Clark', 'State Executive Committeewoman'),
        ('RJ Crawford', 'Immediate Past Cumberland County Chairman'),
        ('Linda Bottoms', 'Vice-Treasurer'),
        ('Colleen Dabkowski', 'Vice Chair'),
        ('Stephanie Dyer', 'Secretary'),
        ('Matthew McClanahan', 'Chair'),
        ('Virginia Houston', 'Treasurer'),
        ('Mike Callahan', 'State Executive Committeeman'),
    )),
)


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, value):
        if value.strip():
            self.parts.append(value.strip())


def verify(path, slug, digest, people):
    raw = Path(path).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != digest:
        raise ValueError(f'{slug}: source snapshot SHA-256 changed: {actual}')
    parser = Text()
    parser.feed(raw.decode('utf-8'))
    page = re.sub(r'\s+', ' ', ' | '.join(parser.parts))
    for person, role in people:
        if not re.search(re.escape(person) + r'\s*\|\s*:?(?:\s*)' + re.escape(role), page):
            raise ValueError(f'{slug}: roster entry missing: {person} / {role}')
    data = json.loads((ROOT / 'states' / 'tn' / 'committee' / f'{slug}.json').read_text())
    if data['coverage'] != 'partial' or data['totals']['filled'] != len(people):
        raise ValueError(f'{slug}: map filled count or coverage differs from {len(people)} roster entries')
    if data['sources'][0]['sha256'] != digest:
        raise ValueError(f'{slug}: map source SHA-256 differs')
    print(f'{slug}: {len(people)} named roles match pinned public-party snapshot; partial coverage')


def verify_washington(roster_path, bylaws_path):
    slug = 'washington-county'
    roster_raw = Path(roster_path).read_bytes()
    bylaws_raw = Path(bylaws_path).read_bytes()
    data = json.loads((ROOT / 'states' / 'tn' / 'committee' / f'{slug}.json').read_text())
    sources = data['sources']
    for raw, source in ((bylaws_raw, sources[0]), (roster_raw, sources[1])):
        if hashlib.sha256(raw).hexdigest() != source['sha256']:
            raise ValueError(f'{slug}: pinned {source["type"]} snapshot SHA-256 changed')
    rules = subprocess.check_output(['pdftotext', '-layout', str(bylaws_path), '-'], text=True)
    expected_rule = (
        'The CEC shall consist of the Chair, Vice Chair, Secretary, Treasurer, Vice',
        'Treasurer, immediate Past Chair, all State Executive Committee members representing the',
        'county, the President of one Tennessee Federated Republican Women club',
        'County Young Republicans',
    )
    for phrase in expected_rule:
        if phrase not in rules:
            raise ValueError(f'{slug}: CEC allocation phrase missing from bylaws: {phrase}')
    page_parser = Text()
    page_parser.feed(roster_raw.decode('utf-8'))
    page = re.sub(r'\s+', ' ', ' | '.join(page_parser.parts))
    cec = page.split('County Executive Committee (CEC)', 1)[1].split(' | Committees | ', 1)[0]
    people = (
        ('Danielle Goodrich', 'Chair'), ('Cliff Vicars', '1st Vice-Chair'),
        ('Dana Jones', 'Secretary'), ('Bill Boswell', 'Treasurer'),
        ('Martha Davenport', 'Vice-Treasurer'), ('Turney Williams', 'Past Chair of the WCRP'),
        ('Brenda Frizzell', 'President, Washington County Federated Republican Women'),
        ('Anita Hodges-Taylor', 'Tennessee state executive committeewoman'),
        ('Todd Fowler', 'Tennessee state executive committeeman'),
    )
    for person, role in people:
        if not re.search(re.escape(person) + r'\s*\|\s*' + re.escape(role), cec):
            raise ValueError(f'{slug}: roster entry missing: {person} / {role}')
    if data['coverage'] != 'full' or data['totals'] != {
        'precincts': 1, 'seats': 10, 'filled': 9, 'empty': 0, 'empty_no_filer': 0, 'unknown': 1,
    }:
        raise ValueError(f'{slug}: expected nine filled of ten allocated seats')
    print(f'{slug}: ten bylaw roles, nine named distinct members, one unknown')


def verify_gibson(roster_path, bylaws_path):
    slug = 'gibson-county'
    data = json.loads((ROOT / 'states' / 'tn' / 'committee' / f'{slug}.json').read_text())
    for path, source in zip((roster_path, bylaws_path), data['sources']):
        raw = Path(path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != source['sha256']:
            raise ValueError(f'{slug}: pinned {source["type"]} snapshot SHA-256 changed')
    parser = Text()
    parser.feed(Path(roster_path).read_text())
    page = re.sub(r'\s+', ' ', ' | '.join(parser.parts))
    people = (
        ('Bob Moore', 'Chair'), ('Alicia Owens', 'Vice Chair'),
        ('Kathy Adkisson', 'Treasurer'), ('Larry Overcast', 'Vice Treasurer'),
        ('Kristian Harrison', 'Secretary'),
    )
    for person, role in people:
        if not re.search(re.escape(person) + r'\s*\|\s*' + re.escape(role), page):
            raise ValueError(f'{slug}: roster entry missing: {person} / {role}')
    if data['coverage'] != 'partial' or data['totals']['filled'] != len(people):
        raise ValueError(f'{slug}: expected five named partial-roster officers')
    print(f'{slug}: five named officers match pinned party snapshot; coverage remains partial')


def verify_williamson(bylaws_path, notice_path, state_sec_path):
    slug = 'williamson-county'
    data = json.loads((ROOT / 'states' / 'tn' / 'committee' / f'{slug}.json').read_text())
    for path, source in zip((bylaws_path, notice_path, state_sec_path), data['sources'][2:5]):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(f'{slug}: pinned {source["type"]} snapshot SHA-256 changed')
    rules = re.sub(r'\s+', ' ', subprocess.check_output(['pdftotext', '-layout', bylaws_path, '-'], text=True))
    for phrase in (
        'APPROVED September 30',
        'Chair, First Vice Chair, Second Vice Chair, Third Vice Chair',
        'immediate Past Chair, all State Executive Committee members representing the county',
        'President of one Tennessee Federated Republican Women club',
        'Chair of the Williamson County Young Republicans',
    ):
        if phrase not in rules:
            raise ValueError(f'{slug}: approved CEC bylaw phrase missing: {phrase}')
    notice = re.sub(r'\s+', ' ', subprocess.check_output(['pdftotext', notice_path, '-'], text=True))
    if 'Republican and Democratic State Executive Committee (Districts 27 & 28)' not in notice:
        raise ValueError(f'{slug}: official county notice does not list SEC districts 27 and 28')
    parser = Text()
    parser.feed(Path(state_sec_path).read_text())
    sec = re.sub(r'\s+', ' ', ' | '.join(parser.parts))
    for name, district in (
        ('Steve Allbrooks', 27), ('Mary Kate Brown', 27),
        ('Chris Morris', 28), ('Angie McClanahan', 28),
    ):
        if not re.search(re.escape(name) + r'\s*\|\s*District ' + str(district), sec):
            raise ValueError(f'{slug}: SEC roster entry missing: {name} / District {district}')
    if data['coverage'] != 'full' or data['totals'] != {
        'precincts': 1, 'seats': 15, 'filled': 13, 'empty': 0, 'empty_no_filer': 0, 'unknown': 2,
    }:
        raise ValueError(f'{slug}: expected 15 allocated roles, 13 filled at source dates')
    print(f'{slug}: approved bylaw allocation and four SEC positions match; two auxiliary roles unknown')


def verify_sumner(notice_path, state_sec_path):
    slug = 'sumner-county'
    data = json.loads((ROOT / 'states' / 'tn' / 'committee' / f'{slug}.json').read_text())
    for path, source in zip((notice_path, state_sec_path), data['sources'][2:4]):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(f'{slug}: pinned {source["type"]} snapshot SHA-256 changed')
    notice = re.sub(r'\s+', ' ', subprocess.check_output(['pdftotext', notice_path, '-'], text=True))
    for role in ('Committeeman', 'Committeewoman'):
        if f'Republican State Executive {role} 18th Senatorial District' not in notice:
            raise ValueError(f'{slug}: official notice missing Republican SEC {role} District 18')
    parser = Text()
    parser.feed(Path(state_sec_path).read_text())
    roster = re.sub(r'\s+', ' ', ' | '.join(parser.parts))
    for person in ('Mark Evans', 'Shannon Burgdorf'):
        if not re.search(re.escape(person) + r'\s*\|\s*District 18', roster):
            raise ValueError(f'{slug}: current SEC District 18 member missing: {person}')
    if data['coverage'] != 'partial' or data['totals'] != {
        'precincts': 1, 'seats': 10, 'filled': 2, 'empty': 0, 'empty_no_filer': 0, 'unknown': 8,
    }:
        raise ValueError(f'{slug}: expected ten roles with only the current SEC pair filled')
    print(f'{slug}: one SEC district and its two current members verified; county capacity remains partial')


def verify_fentress(roster_path):
    slug = 'fentress-county'
    data = json.loads((ROOT / 'states' / 'tn' / 'committee' / f'{slug}.json').read_text())
    raw = Path(roster_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != data['sources'][0]['sha256']:
        raise ValueError(f'{slug}: pinned officer roster SHA-256 changed')
    parser = Text()
    parser.feed(raw.decode('utf-8'))
    page = re.sub(r'\s+', ' ', ' | '.join(parser.parts))
    for role, person in (
        ('Chairman', 'Ernie Ball'), ('Secretary', 'David Melcher'),
        ('Vice Chair', 'Mary Gail'), ('Treasurer', 'Troy Hardy'),
        ('Vice Treasurer', 'Ann Gray'),
    ):
        if f'{role}, {person}' not in page:
            raise ValueError(f'{slug}: officer missing: {role} / {person}')
    if data['coverage'] != 'partial' or data['totals']['filled'] != 5:
        raise ValueError(f'{slug}: expected five named officers with partial coverage')
    print(f'{slug}: five current named officers verified; draft county bylaws do not establish capacity')


if __name__ == '__main__':
    if len(sys.argv) not in (5, 7, 10, 12, 13):
        sys.exit('Usage: verify-tennessee-cec-rosters.py rutherford.html cumberland.html washington.html washington-bylaws.pdf [gibson.html gibson-bylaws.pdf [williamson-bylaws.pdf williamson-notice.pdf state-sec.html [sumner-notice.pdf state-sec.html [fentress.html]]]]')
    for path, (slug, digest, people) in zip(sys.argv[1:], ROSTERS):
        verify(path, slug, digest, people)
    verify_washington(sys.argv[3], sys.argv[4])
    if len(sys.argv) >= 7:
        verify_gibson(sys.argv[5], sys.argv[6])
    if len(sys.argv) >= 10:
        verify_williamson(sys.argv[7], sys.argv[8], sys.argv[9])
    if len(sys.argv) >= 12:
        verify_sumner(sys.argv[10], sys.argv[11])
    if len(sys.argv) == 13:
        verify_fentress(sys.argv[12])
