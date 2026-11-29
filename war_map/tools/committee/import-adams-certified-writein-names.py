#!/usr/bin/env python3
"""Attach visually verified Adams 2025 certified write-in names to filled seats.

The county's scanned winners list is pinned by SHA-256. This importer checks
OCR on manually reviewed pages and attaches names only where the existing
seat statuses already mark the same number of people filled. Pages with
unresolved draws do not name those drawn places. Re-review scans after updates.
"""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'committee/adams.json'
URL = 'https://www.adamscountypa.gov/getmedia/575d07bc-6b97-44d7-90ca-cd1aad4ae3ad/e_Republican-Committee-Write-Ins.pdf'
SHA = 'd3665ae3da4d908a1a51dcf8627f1106898c79c4befebc1ecb17e4e4d12d8915'
CHECKED = '2026-11-28'
# Page, map precinct, printed heading, certified named winners. Cumberland 2's
# three tied candidates under "Draw 2" are deliberately omitted.
PAGES = [
    (1, 'Abbottstown', 'Abbottstown', ['Travis Johnson', 'Debbie Shearer', 'Nancy Posey']),
    (5, 'Bonneauville', 'Bonneauville', ['Josh Turner', 'Gary Heagy']),
    (6, 'Butler', 'Butler', ['Richard A Funt', 'Thomas May', 'Michael DeBroeck', 'Rick Bower', 'Kathleen Bower']),
    (7, 'Carroll Valley 1', 'Carroll Valley #1', ['Laura Mathews', 'Yvette Florian', 'Bruce Carr', 'Zachary White', 'Mark Ounan', 'David Lillard']),
    (8, 'Carroll Valley 2', 'Carroll Valley #2', ['Tony Wivell', 'John Schubring', 'Catherine Schubring', 'Ron Harris', 'Rick Renn', 'Daniel J Riley']),
    (9, 'Cumberland 1', 'Cumberland Twp #1', ['Jason Jenkins']),
    (10, 'Cumberland 2', 'Cumberland #2', ['Colin Arnold']),
    (12, 'Cumberland 4', 'Cumberland Twp #4', ['Braden Glenny', 'Michelle Glenny', 'Paige Glenny']),
    (14, 'Franklin 1', 'Franklin #1', ['Aimee Hagan', 'Howard Hagan', 'Suzanne Bryson', 'Matt Williams']),
    (15, 'Franklin 2', 'Franklin #2', ['Jeremiah Light']),
    (16, 'Freedom', 'Freedom', ['Judith Bugert', 'Kathleen M Carroll', 'Earl Shrawder']),
    (18, 'Gettysburg 1', 'Gettysburg #1', ['J Hunter Hartman', 'Andrew Biesecker', 'Leah Sieber', 'Paul A Templin']),
    (19, 'Gettysburg 2', 'Gettysburg #2', ['Garrett Bumps']),
    (22, 'Hamiltonban', 'Hamiltonban', ['Carol Leaman', 'Donald Leaman Jr', 'William Leaman', 'Greg Gipe', 'Meagan Becker', 'Benjamin Becker']),
    (23, 'Highland', 'Highland', ['Ryan Morris', 'Kevin Legg']),
    (26, 'Littlestown 2', 'Littlestown #2', ['Paul Hardy', 'Patricia Abrams', 'Wayne Redding', 'Jerry Gorline']),
    (27, 'McSherrystown 1', 'McSherrystown #1', ['Cynthia Blum']),
    (28, 'Menallen', 'Menallen', ['Melissa Anders', 'Lisa Patrick', 'Blaine Paulus, Jr']),
    (29, 'Mt Joy 1', 'Mt Joy #1', ['Ruth Haines']),
    (30, 'Mt Joy 2', 'Mt Joy #2', ['Walter J Wright', 'Chad Yingling', 'Craig L Yingling', 'Scott Shriver', 'Amanda Martin', 'David Williams']),
    (31, 'Mt Pleasant 1', 'Mt Pleasant #1', ['Miranda Leigh Blazek', 'Nathaniel Myers', 'James G Tavenner', 'Hunter J Shaffer']),
    (32, 'Mt Pleasant 2', 'Mt Pleasant #2', ['Christopher Livelsberger', 'Kimberly Livelsberger']),
    (33, 'New Oxford', 'New Oxford', ['Jeff Lebo']),
    (35, 'Oxford 2', 'Oxford #2', ['Don Forest', 'Robert Meckley', 'Dwight Mummert', 'Mary Forrest', 'Linda Paul', 'Donna Dorr', 'Donald Dorr']),
    (36, 'Reading 1', 'Reading #1', ['Donald Godfrey', 'Janet Emrich']),
    (37, 'Reading 2', 'Reading #2', ['Stanley Weidler', 'Chelsea Stoner', 'Jennifer Goldhahn']),
    (41, 'Tyrone', 'Tyrone', ['Kurt Anschuetz', 'Todd W Gardner']),
    (42, 'Union', 'Union', ['Emily Koons', 'William Barthel', 'Wanda Barthel', 'Melinda Jones', 'Carolyn Lawrence', 'Thomas McClay']),
    (43, 'York Springs', 'York Springs', ['Nina Tipler']),
]


def page_text(pdf, page):
    with tempfile.TemporaryDirectory(prefix='adams-writein-') as folder:
        png = Path(folder) / 'page'
        subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-r', '120',
                        '-gray', '-singlefile', '-png', str(pdf), str(png)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return subprocess.check_output(['tesseract', str(png) + '.png', 'stdout'],
                                       text=True, stderr=subprocess.DEVNULL)


def main(pdf):
    pdf = Path(pdf)
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == SHA, 'County scan changed; review before updating'
    doc = json.loads(TARGET.read_text())
    assert doc['totals']['seats'] == 331 and doc['totals']['filled'] == 108
    source = [s for s in doc['sources'] if s['url'] == URL]
    assert len(source) == 1
    source[0]['sha256'] = SHA
    precincts = {p['name']: p for p in doc['precincts']}
    attached = 0
    for page, precinct_name, printed_heading, names in PAGES:
        text = page_text(pdf, page)
        assert printed_heading in text, f'Page {page} heading mismatch'
        assert all(name in text for name in names), f'Page {page} names changed'
        if page == 10:
            assert 'Draw 2' in text and text.index('Colin Arnold') < text.index('Draw 2')
        else:
            assert 'Draw ' not in text, f'Page {page} includes an unresolved draw'
        filled = [seat for seat in precincts[precinct_name]['seats'] if seat['status'] == 'filled']
        assert len(filled) == len(names), f'{precinct_name}: filled count differs from names'
        for seat, name in zip(filled, names):
            assert seat.get('holder', name) == name, f'{precinct_name}: existing name conflict'
            seat['holder'] = name
            seat['source_url'] = URL
            seat['source_checked_at'] = CHECKED
            attached += 1
    old_suffix = ('Twenty-four already-filled certified write-in seats in seven precincts now carry '
                  'names transcribed from the county scan (pages 1, 5–10). Other winner names are '
                  'not transcribed; unresolved draws and all unknown seats remain unknown.')
    doc['notes'] = doc['notes'].replace(old_suffix, '').rstrip()
    doc['notes'] = re.sub(
        r'\s+\d+ already-filled certified write-in seats in \d+ precincts now carry names '
        r'transcribed from visually reviewed county scan pages\. Other winner names are not '
        r'transcribed; unresolved draws and all unknown seats remain unknown\.$',
        '', doc['notes']).rstrip()
    suffix = (f'{attached} already-filled certified write-in seats in {len(PAGES)} precincts now carry '
              'names transcribed from visually reviewed county scan pages. Other winner names are '
              'not transcribed; unresolved draws and all unknown seats remain unknown.')
    if suffix not in doc['notes']:
        doc['notes'] = doc['notes'].rstrip() + ' ' + suffix
    doc['checked_at'] = CHECKED
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')
    print('Adams:', attached, 'certified write-in names attached; seat totals unchanged')


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: import-adams-certified-writein-names.py <county-winners.pdf>'
    main(sys.argv[1])
