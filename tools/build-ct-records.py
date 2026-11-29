#!/usr/bin/env python3
"""Build the Connecticut snapshot from CGA bill HTML and layout-preserving vote PDF text."""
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
CGA = "https://www.cga.ct.gov"
SESSION = 2026
ADJOURNMENT = f"{CGA}/2026/jnl/h/pdf/2026HJL00506-R00-JNL.PDF"
WATCH = {
    "HB05001": "Absentee voting and election administration",
    "HB05004": "Child welfare accountability",
    "HB05340": "Renewable power generation",
    "HB05350": "Consumer protections",
    "SB00004": "Data privacy and consumer protection",
    "SB00005": "Artificial intelligence requirements",
}
HOUSE_ALIASES = {
    "KAVROSDEGRAW": "Eleni DeGraw",
    "LAMARKMUIR": "Renee Muir",
    "SANCHEZE": "Manny Sanchez",
}
CHOICE = {"Y": "Yea", "N": "Nay", "X": "Absent", "A": "Absent"}
BALLOT = re.compile(r"(?<!\S)([YNXA])\s+(.+?)(?=\s{2,}[YNXA]\s+|\s*$)")
HEADERS = {
    "Yea": r"Those voting Yea",
    "Nay": r"Those voting Nay",
    "Absent": r"Those absent and not voting",
}
LINK = re.compile(r'<a href="(/2026/VOTE/[^"]+)">([^<]+)</a>', re.I)

def normalize(value):
    return re.sub(r"[^A-Z0-9]", "", unicodedata.normalize("NFKD", value.upper()))

def bill_url(bill):
    return f"{CGA}/asp/CGABillStatus/cgabillstatus.asp?bill_num={bill}&selBillType=Bill&which_year={SESSION}"

def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]+>", "", value)).split())

def history(source):
    content = source.split("Bill History", 1)[1]
    return [(datetime.strptime(d, "%m/%d/%Y").date().isoformat(), clean(action)) for d, action in re.findall(
        r"<td[^>]*data-value='\d+'[^>]*>([0-9/]+)</td><td[^>]*>.*?</td><td>(.*?)</td>", content, re.S
    )]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("open_states_csv", type=Path)
    parser.add_argument("--checked", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    directory = args.directory
    with args.open_states_csv.open(newline="") as source:
        csv_people = {row["id"]: row for row in csv.DictReader(source)}
    people = json.loads((ROOT / "state-directory/ct.json").read_text())["people"]
    by_name = {person["name"]: person for person in people}
    house = defaultdict(dict)
    senate = {}
    for person in people:
        identity = person["id"]
        row = csv_people[identity]
        last = row["family_name"]
        if person["chamber"] == "upper":
            senate[person["district"]] = (identity, normalize(last))
        else:
            for key in (normalize(last), normalize(last + row["given_name"][:1])):
                house[key][identity] = person
    for key, name in HOUSE_ALIASES.items():
        person = by_name[name]
        house[key] = {person["id"]: person}

    votes = []
    watches = []
    for page in sorted(directory.glob("ct-[hs]b*")):
        html = page.read_text(errors="replace")
        paths = LINK.findall(html)
        if not paths:
            continue
        bill = re.search(r"-R00([HS]B\d{5})-", paths[0][0], re.I)[1].upper()
        bill_id = bill[:2] + str(int(bill[2:]))
        bill_title = clean(re.search(r"<h4>(AN ACT[^<]+)</h4>", html, re.I)[1]).rstrip(".").capitalize()
        if bill in WATCH:
            [latest, *_] = history(html)
            action_date, action = latest
            assert action_date <= str(args.checked)
            watches.append({
                "id": bill_id, "title": WATCH[bill],
                "status": action + " in the 2026 regular session. Track implementation through the official act.",
                "action_date": action_date, "url": bill_url(bill), "source_url": bill_url(bill),
            })
        for path, label in paths:
            file = directory / (path.rsplit("/", 1)[1].lower() + ".txt")
            if not file.is_file():
                continue
            text = file.read_text()
            header, roll = text.split("The following is the roll call vote:", 1)
            month, day = map(int, re.search(r"Taken on (\d+)/(\d+)", header).groups())
            vote_date = date(SESSION, month, day)
            expected = {choice: int(re.search(pattern + r"[.\s]+(\d+)", header)[1])
                        for choice, pattern in HEADERS.items()}
            parsed = [(CHOICE[raw], name) for line in roll.strip().splitlines() for raw, name in BALLOT.findall(line)]
            assert Counter(choice for choice, _ in parsed) == Counter(expected), path
            upper = "/VOTE/S/" in path.upper()
            choices = {}
            for choice, name in parsed:
                if upper:
                    district, voter = name.split(maxsplit=1)
                    identity, surname = senate[district]
                    assert normalize(voter).endswith(surname), (path, name)
                else:
                    [identity] = house[normalize(name)]
                assert identity not in choices, (path, name)
                choices[identity] = choice
            number = re.search(r"Vote (\d+)", label)[1]
            votes.append({
                "id": f"{'S' if upper else 'H'}-{number}",
                "title": f"{bill_id} · {WATCH.get(bill, bill_title)} · {'Senate' if upper else 'House'} roll call {number}",
                "date": vote_date.isoformat(), "chamber": "upper" if upper else "lower",
                "url": CGA + path, "bill_url": bill_url(bill), "counts": expected,
                "choices": choices,
            })
    output = {
        "checked_at": str(args.checked),
        "bills": sorted(watches, key=lambda row: row["action_date"], reverse=True),
        "votes": sorted(votes, key=lambda row: row["date"], reverse=True),
        "sources": [
            {"label": "General Assembly bill status", "url": f"{CGA}/asp/CGABillStatus/CGABillStatus.asp"},
            {"label": "2026 public and special acts", "url": f"{CGA}/lco/statutes-actsno.asp"},
            {"label": "House journal and adjournment (May 6, 2026)", "url": ADJOURNMENT},
            {"label": "General Assembly session schedule", "url": f"{CGA}/calsession.asp"},
        ],
    }
    target = ROOT / "state-directory/ct-records.json"
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(watches)} bills, {len(votes)} roll calls and {sum(len(v['choices']) for v in votes)} matched vote choices.")

if __name__ == "__main__":
    main()
