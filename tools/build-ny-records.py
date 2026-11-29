#!/usr/bin/env python3
"""Build the New York snapshot from official Senate bill pages."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
SENATE = "https://www.nysenate.gov"
WATCH = {
    "A1466": "New York Health Act",
    "A1749": "Packaging reduction and recycling infrastructure",
    "A4877": "Rent emergency stabilization for tenants",
    "S9885": "Nonpublic school safety equipment reimbursement",
}
SUBJECTS = {
    **WATCH,
    "S9406": "No Toxics Tent Act",
}
LABELS = {
    "aye": "Yea", "nay": "Nay", "absent": "Absent",
    "excused": "Excused", "abstained": "Abstain",
}
ACTION_ROW = re.compile(
    r'class="c-bill--actions-table-col1">([^<]+)</td>\s*'
    r'<td class="c-bill--actions-table-col2">(.*?)</td>', re.S
)
FLOOR_DETAILS = re.compile(
    r'class="c-bill-action-version [^"]+">\s*([AS]\d+[A-Z]?)\s*</span>(?:(?!c-bill-action-version).)*?'
    r'class="c-vote-detail--date">\s*Floor\s+Vote:\s*(\w+\s+\d{1,2},\s+\d{4})</h3>(.*?)</li>\s*</ul>\s*</li>\s*</ul>', 
    re.S,
)
GROUP = re.compile(
    r'class="c-detail--section-title">\s*([a-z ]+)\s*\((\d+)\)</div>\s*<ul class="c-votes--items">(.*?)</ul>',
    re.S,
)

def normalize(value):
    value = re.sub(r"\b(?:jr|sr|ii|iii)\.?$", "", value.lower()).strip()
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", value))

def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]+>", "", value)).split())

def bill_url(bill):
    return f"{SENATE}/legislation/bills/2025/{bill}"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("open_states_csv", type=Path)
    parser.add_argument("--checked", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    roster = json.loads((ROOT / "state-directory/ny.json").read_text())["people"]
    identities = {person["id"] for person in roster}
    senate = defaultdict(list)
    with args.open_states_csv.open(newline="") as stream:
        for person in csv.DictReader(stream):
            if person["current_chamber"] == "upper" and person["id"] in identities:
                senate[normalize(person["family_name"])].append(person["id"])

    watches = []
    votes = []
    for path in sorted(args.directory.glob("ny-[as][0-9]*")):
        html = path.read_text(errors="replace")
        bill = path.name.removeprefix("ny-").upper()
        canonical = re.search(r"<title>NY State (?:Assembly|Senate) Bill 2025-([AS]\d+[A-Z]?)", html)[1]
        if bill in WATCH:
            action_date, history = ACTION_ROW.search(html).groups()
            action_date = datetime.strptime(action_date, "%b %d, %Y").date()
            assert action_date <= args.checked, bill
            action = clean(re.search(r'class="c-bill--action-line-[^"]+">([^<]+)', history)[1])
            watches.append({
                "id": canonical, "title": WATCH[bill],
                "status": action[0].upper() + action[1:],
                "action_date": action_date.isoformat(), "url": bill_url(bill),
            })

        for vote_bill, stamp, detail in FLOOR_DETAILS.findall(html):
            vote_date = datetime.strptime(stamp, "%b %d, %Y").date()
            choices = {}
            counts = {}
            unmatched = []
            for label, total, names in GROUP.findall(detail):
                label = LABELS[label.strip()]
                voter_names = re.findall(r'<a href="https://www.nysenate.gov/senators/([^"]+)">([^<]+)', names)
                assert len(voter_names) == int(total), (bill, stamp, label)
                counts[label] = int(total)
                for slug, name in voter_names:
                    matched = [] if slug == "sean-m-ryan/landing" else senate[normalize(clean(name))]
                    assert len(matched) <= 1, (bill, name, matched)
                    if not matched:
                        unmatched.append({"name": clean(name), "choice": label})
                        continue
                    [identity] = matched
                    assert identity not in choices, (bill, stamp, name)
                    choices[identity] = label
            assert sum(counts.values()) == len(choices) + len(unmatched) == 63, (bill, counts)
            assert Counter(choices.values()) + Counter(row["choice"] for row in unmatched) == Counter(counts), bill
            votes.append({
                "id": f"{vote_bill}-S-{vote_date.isoformat()}",
                "title": f"{vote_bill} · {SUBJECTS[bill]} · Senate floor vote",
                "date": vote_date.isoformat(), "chamber": "upper",
                "url": bill_url(bill) + "#panel-votes", "bill_url": bill_url(bill),
                "counts": counts, "choices": choices,
                **({"unmatched": unmatched} if unmatched else {}),
            })
    output = {
        "checked_at": str(args.checked),
        "bills": sorted(watches, key=lambda row: row["action_date"], reverse=True),
        "votes": sorted(votes, key=lambda row: row["date"], reverse=True),
        "sources": [
            {"label": "State Senate bill search", "url": f"{SENATE}/legislation"},
            {"label": "State Senate session calendar", "url": f"{SENATE}/calendar"},
            {"label": "State Assembly bill search and floor votes", "url": "https://nyassembly.gov/leg/"},
        ],
    }
    assert output["bills"] and output["votes"]
    target = ROOT / "state-directory/ny-records.json"
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(watches)} bills, {len(votes)} roll calls and {sum(len(v['choices']) for v in votes)} matched vote choices.")

if __name__ == "__main__":
    main()
