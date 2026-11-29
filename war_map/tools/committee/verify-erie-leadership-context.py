#!/usr/bin/env python3
"""Pin Erie GOP's current leadership page without inferring precinct seats.

Save https://eriepa.gop/leadership/ as HTML and pass it here. County officers,
state committee members, and regional chairs are not matched to the 2026
precinct committee-person contests by this page. Review a changed snapshot.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'committee/erie.json'
URL = 'https://eriepa.gop/leadership/'
SHA = '9b03bced894eb4c29bef2e0974247cffb91b3cd2ffbb2a3a0e3d756a7688792d'
CHECKED = '2026-11-28'
NAMES = ('Cliff Smathers', 'Brian Shank', 'Kerry Kerr', 'Rose Kuhn',
         'Michelle Previte', 'John Guyton', 'Dana Richter', 'Bill Kuhn',
         'Jan Bartlett', 'Angela Barsotti')
NOTE = ('The county GOP leadership page checked November 28, 2026 lists county officers, '
        'state committee members, and regional chairs, but no precinct committee-person roster. '
        'Those leadership roles are not assigned to the 149 precinct contests.')


def main(path):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SHA, 'Erie GOP page changed; review before updating'
    html = raw.decode('utf-8', errors='replace')
    assert all(name in html for name in NAMES), 'Expected leadership roster changed'
    data = json.loads(TARGET.read_text())
    assert data['totals']['seats'] == 298
    source = {'url': URL, 'title': 'Erie County GOP current leadership page; officers and regional chairs, not a precinct committee roster',
              'type': 'source_directory', 'as_of': CHECKED, 'sha256': SHA}
    if not any(s['url'] == URL for s in data['sources']):
        data['sources'].append(source)
    assert sum(s['url'] == URL for s in data['sources']) == 1
    assert next(s for s in data['sources'] if s['url'] == URL) == source
    if NOTE not in data['notes']:
        data['notes'] = data['notes'].rstrip() + ' ' + NOTE
    data['checked_at'] = CHECKED
    TARGET.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    print(f"Erie: leadership context verified; {data['totals']['unknown']} precinct statuses remain unknown")


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: verify-erie-leadership-context.py <leadership.html>'
    main(sys.argv[1])
