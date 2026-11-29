#!/usr/bin/env python3
"""Build atlas records from cached official South Carolina legislation and vote PDFs."""
import argparse
from collections import defaultdict
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET

ROOT = "https://www.scstatehouse.gov"
ACTS = ROOT + "/listofacts?O=ED&Y=2026"
PREFILE = ROOT + "/sessphp/prefil27"
BILL = ROOT + "/billsearch.php?billnumbers={}&session=126&summary=B"
VOTE = ROOT + "/votehistory.php?KEY={}"
BILLS = {
    "5217": (207, "Deer tags", "2027-01-02"),
    "3872": (143, "Hunting Heritage Protect Act", "2027-01-01"),
    "4679": (150, "South Carolina Drone Regulation and Public Safety Act", "2027-01-01"),
    "4813": (155, "Magistrate court fees and costs", "2027-01-01"),
    "4270": (214, "Eviction law changes", "2027-01-01"),
    "4591": (237, "Stop Harm from Addictive Social Media Act", "2027-01-01"),
    "5538": (257, "Guarantee Banking Act", "2026-12-30"),
}
LABELS = {"YEAS": "Yea", "AYES": "Yea", "NAYS": "Nay", "EXCUSED ABSENCE": "Excused", "NOT VOTING": "Absent", "ABSTAIN": "Abstain"}
HEADER = re.compile(r"^(?:YEAS|AYES|NAYS|EXCUSED ABSENCE|NOT VOTING|ABSTAIN) - \d+$", re.I)
NS = {"x": "http://www.w3.org/1999/xhtml"}
SUFFIX = {"jr", "sr", "ii", "iii", "iv"}

# Expanded formal names checked against the official member biographies.
ALIASES = {
    'Burns, James Mikell': 'Mike Burns',
    'Bustos, Joseph M.': 'Joe Bustos',
    'Caskey, Micajah P., IV': 'Micah Caskey',
    'Chapman, Donald G.': 'Don Chapman',
    'Chumley, William M.': 'Bill Chumley',
    'Clyburn, William': 'Bill Clyburn',
    'Forrest, Cally R., Jr.': 'Cal Forrest',
    'Guest, Thomas Duval, Jr.': 'Val Guest',
    'Hager, William': 'Bill Hager',
    'Harris, Robert J.': 'Rob Harris',
    'Hart, Christopher R.': 'Chris Hart',
    'Hartnett, Thomas F., Jr.': 'Tom Hartnett',
    'Hartz, Charles V.': 'Charlie Hartz',
    'Herbkersman, William G.': 'Bill Herbkersman',
    'Hiott, David R.': 'Davey Hiott',
    'Hixon, William M.': 'Bill Hixon',
    'Johnson, Jeffrey E.': 'Jeff Johnson',
    'Jordan, Wallace H., Jr.': 'Jay Jordan',
    'Kilmartin, John Gregory': 'Jay Kilmartin',
    'McGinnis, Timothy A.': 'Tim McGinnis',
    'Moore, JA': 'J.A. Moore',
    'Pope, Thomas E.': 'Tommy Pope',
    'Smith, Marvin': 'Mark Smith',
    'Stavrinakis, Leonidas E.': 'Leon Stavrinakis',
    'Wetmore, Elizabeth': 'Spencer Wetmore',
    'White, Joseph S.': 'Joe White',
    'Whitmire, William R.': 'Bill Whitmire',
    'Yow, Richard L.': 'Richie Yow',
    'Alexander, Thomas C.': 'Tom Alexander',
    'Campsen, George E., III': 'Chip Campsen',
    'Chaplin, JD': 'J.D. Chaplin',
    'Corbin, Thomas D.': 'Tom Corbin',
    'Gambrell, Michael W.': 'Mike Gambrell',
    'Grooms, Lawrence K.': 'Larry Grooms',
    'Leber, Matthew W.': 'Matt Leber',
    'Verdin, Daniel B., III': 'Danny Verdin',
}


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", text)).split())


def tokens(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace("'", "")
    return re.findall(r"[a-z0-9]+", s)


def name_key(name):
    surname, given = name.split(",", 1)
    return tuple(tokens(surname)), tuple(tokens(given))


def find_person(label, people):
    if label in ALIASES:
        return next((p["id"] for p in people if p["name"] == ALIASES[label]), None)
    surname, given = name_key(label)
    hits = []
    for p in people:
        parts = tokens(p["name"])
        if parts[-1] in SUFFIX:
            parts.pop()
        if tuple(parts[-len(surname):]) != surname:
            continue
        first = parts[0]
        if first in given or any(len(x) == 1 and x == first[0] for x in given):
            hits.append(p["id"])
    return hits[0] if len(hits) == 1 else None


def read_pdf(xml):
    groups = defaultdict(list)
    counts = {}
    active = None
    for page in ET.parse(xml).findall(".//x:page", NS):
        lines = defaultdict(list)
        for word in page.findall(".//x:word", NS):
            lines[round(float(word.attrib["yMin"]), 2)].append((float(word.attrib["xMin"]), word.text or ""))
        for y in sorted(lines):
            words = sorted(lines[y])
            text = " ".join(word for _, word in words)
            if HEADER.fullmatch(text):
                group, count = text.rsplit(" - ", 1)
                active = LABELS[group.upper()]
                counts[active] = int(count)
                continue
            if not active or text.startswith("Page "):
                continue
            names = []
            for x, word in words:
                if any(abs(x - column) < 0.12 for column in (73.7, 243.78, 413.86)):
                    names.append([])
                if names:
                    names[-1].append(word)
            for name in (" ".join(name) for name in names):
                if "," in name:
                    groups[active].append(name)
    assert counts, xml
    assert {k: len(groups[k]) for k in counts} == counts, (xml, counts, {k:len(v) for k,v in groups.items()})
    return counts, groups


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--roster", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--checked-at", required=True)
    args = p.parse_args()
    people = json.loads(args.roster.read_text())["people"]
    bills, votes = [], []
    all_missed = set()
    for number, (act, title, effective) in BILLS.items():
        history = (args.cache / f"sc-{number}.html").read_text()
        actions = [clean(row) for row in re.findall(r'<tr class="actionrow .*?</tr>', history, re.S)]
        signed = next(re.match(r"(\d\d/\d\d/\d\d) Signed By Governor", action, re.I)[1]
                      for action in actions if re.search(r"Signed By Governor", action, re.I))
        assert any(f"Act No. {act}" in action for action in actions)
        short_date = datetime.fromisoformat(effective).strftime("%m/%d/%y")
        assert any(f"Effective date {short_date}" in action for action in actions)
        bills.append({
            "id": "H" + number, "title": title,
            "status": f"Enacted as Act {act} of 2026. Effective {datetime.fromisoformat(effective):%B} {int(effective[-2:])}, {effective[:4]}.",
            "action_date": datetime.strptime(signed, "%m/%d/%y").date().isoformat(),
            "url": BILL.format(number), "source_url": ACTS,
        })
        index = (args.cache / f"sc-list-{number}.html").read_text()
        for key in sorted(set(re.findall(r"KEY=(\d+)", index))):
            cache = args.cache / "sc-votes" / key
            text = cache.with_suffix(".txt").read_text()
            if text.strip().startswith("Invalid vote"):
                continue
            header = re.search(r"(House|Senate) Roll Call Vote Number (\d+).*?(\d\d/\d\d/\d{4}) [^\n]+\n\s*(.*?)\s*\n\s*RESULT:", text, re.S)
            assert header, key
            chamber = "lower" if header[1] == "House" else "upper"
            date = datetime.strptime(header[3], "%m/%d/%Y").date().isoformat()
            counts, groups = read_pdf(cache.with_suffix(".xml"))
            totals = re.search(r"\b(?:Yeas|Ayes): \d+; Nays: \d+[^\n]*", text)[0]
            for group, count in re.findall(r"(Yeas|Ayes|Nays|Excused Absence|Not Voting|Abstain): (\d+)", totals):
                assert counts.get(LABELS[group.upper()], 0) == int(count), (key, group)
            scope = [p for p in people if p["chamber"] == chamber]
            choices, unresolved = {}, []
            for category, labels in groups.items():
                for label in labels:
                    if match := find_person(label, scope):
                        assert match not in choices, (key, label)
                        choices[match] = category
                    else:
                        unresolved.append(label)
                        all_missed.add((chamber, label))
            assert choices
            motion = " ".join(header[4].split())
            votes.append({
                "id": f"{header[1][0]}-{header[2]}", "title": f"H{number} {title} — {motion}",
                "date": date, "chamber": chamber, "url": VOTE.format(key), "bill_url": BILL.format(number),
                "choices": choices, "official_counts": counts, "unmatched_member_labels": unresolved,
            })
    assert len(set(v["id"] for v in votes)) == len(votes)
    result = {
        "checked_at":args.checked_at,
        "bill_note":"These watch measures were signed in 2026 and take effect in late December 2026 or early January 2027. The action date is the governor’s signature date. Check the legislature’s prefiling page for the upcoming session.",
        "sources":[{"label":"South Carolina Legislature list of 2026 acts","url":ACTS},
                   {"label":"South Carolina Legislature 2027–2028 prefiling calendar","url":PREFILE}],
        "bills":bills, "votes":sorted(votes,key=lambda x:x["date"],reverse=True),
    }
    for item in sorted(all_missed): print(*item)
    args.output.write_text(json.dumps(result, ensure_ascii=False,indent=2)+"\n")


if __name__ == "__main__":
    main()
