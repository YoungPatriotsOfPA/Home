"""Assemble verified WI bill implementation watches and named floor roll calls."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re

ROOT = "https://docs.legis.wisconsin.gov/2025"
WATCH = {
    "AB130": ("PFAS enforcement", 200),
    "AB131": ("PFAS response and funding programs", 201),
    "AB911": ("Battery recycling program funding", 171),
    "AB957": ("Internet crimes against children investigations staffing", 216),
    "AB968": ("Virtual currency kiosk regulation", 226),
}
ROLLS = {
    "av0298": ("AB131", "PFAS response and funding programs, Assembly passage"),
    "av0299": ("AB130", "PFAS enforcement, Assembly passage"),
    "av0300": ("AB387", "Corrections to the state budget, Assembly passage"),
    "sv0253": ("AB911", "Battery recycling program funding, Senate concurrence"),
    "sv0255": ("AB957", "Internet crimes against children investigations staffing, Senate concurrence"),
    "sv0258": ("AB1034", "UW athletics name, image and likeness, Senate concurrence"),
    "sv0259": ("AB387", "Corrections to the state budget, Senate concurrence"),
    "sv0260": ("AB968", "Virtual currency kiosk regulation, Senate concurrence"),
}


def normalized(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def cells(row):
    return [unescape(re.sub("<[^>]*>", "", cell)).strip()
            for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]


def votes_from_assembly(page):
    rows = []
    for table in re.findall(r'<table class="assembly-names">(.*?)</table>', page, re.S):
        for row in re.findall(r"<tr>(.*?)</tr>", table, re.S):
            fields = cells(row)
            if not fields or not fields[3]:
                continue
            choices = [choice for choice, flag in zip(("Yea", "Nay", "Not Voting"), fields[:3]) if flag]
            if len(choices) != 1:
                raise ValueError(f"Unexpected choice {fields}")
            rows.append((choices[0], fields[3]))
    official = {
        choice: int(re.search(rf"{token} - (\d+)", page)[1])
        for token, choice in (("AYES", "Yea"), ("NAYS", "Nay"), ("NOT VOTING", "Not Voting"))
    }
    return rows, official


def votes_from_senate(page):
    rows = []
    official = {}
    choices = {"AYES": "Yea", "NAYS": "Nay", "NOT VOTING": "Not Voting"}
    for label, count, table in re.findall(
        r'<td class="vote-count">(.*?) - (\d+)</td>\s*<td>\s*<table class="senate-names">(.*?)</table>', page, re.S
    ):
        choice = choices[label]
        official[choice] = int(count)
        rows.extend((choice, name) for name in cells(table) if name)
    return rows, official


def people_lookup(path):
    members = defaultdict(set)
    with path.open() as file:
        for person in csv.DictReader(file):
            chamber = person["current_chamber"]
            family = person["family_name"]
            given = person["given_name"]
            for alias in (family, f"{family}, {given[:1]}"):
                members[chamber, normalized(alias)].add(person["id"])
            if chamber == "upper" and person["name"] == "Kristin Dassler-Alfheim":
                members[chamber, "dassleralfhei"].add(person["id"])
            if chamber == "lower" and person["name"] == "Robin Vos":
                members[chamber, "speaker"].add(person["id"])
    return members


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("people", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checked-at", required=True)
    args = parser.parse_args()

    bills = []
    for bill, (title, act) in WATCH.items():
        page = (args.sources / f"{bill.lower()}.html").read_text()
        published = re.search(r"Published (\d+-\d+-\d{4})", page)
        if not published or f"2025 Wisconsin Act {act}" not in page:
            raise ValueError(f"Unverified act or publication date for {bill}")
        date = datetime.strptime(published[1], "%m-%d-%Y").date().isoformat()
        if date > args.checked_at:
            raise ValueError(f"Future date for {bill}")
        url = f"{ROOT}/proposals/{bill.lower()}"
        bills.append({"id": bill, "title": title, "status": f"Enacted as 2025 Wisconsin Act {act}.",
                      "action_date": date, "url": url, "source_url": url})

    members = people_lookup(args.people)
    votes = []
    for document, (bill, title) in ROLLS.items():
        page = (args.sources / f"{document}.html").read_text()
        chamber, branch = ("lower", "assembly") if document.startswith("a") else ("upper", "senate")
        read_vote = votes_from_assembly if chamber == "lower" else votes_from_senate
        rows, official = read_vote(page)
        tally = Counter(choice for choice, _ in rows)
        if not official or set(tally).difference(official) or any(tally[c] != n for c, n in official.items()):
            raise ValueError(f"Official tally mismatch for {document}: {tally}, {official}")
        date = re.search(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), (\w+ \d+, \d{4})", page)
        date = datetime.strptime(date[1], "%B %d, %Y").date().isoformat()
        choices = {}
        unmatched = []
        for choice, name in rows:
            matches = members[chamber, normalized(name)]
            if len(matches) != 1:
                unmatched.append(name)
                continue
            key = next(iter(matches))
            if key in choices:
                raise ValueError(f"Duplicate name join for {key} in {document}")
            choices[key] = choice
        if unmatched:
            print(document, "unmatched:", unmatched)
        votes.append({"id": f"{bill}-{chamber}", "title": title, "date": date, "chamber": chamber,
                      "url": f"{ROOT}/related/votes/{branch}/{document}",
                      "bill_url": f"{ROOT}/proposals/{bill.lower()}", "choices": choices,
                      "official_counts": official, "unmatched": unmatched})

    records = {
        "checked_at": args.checked_at,
        "bills": sorted(bills, key=lambda bill: bill["action_date"], reverse=True),
        "bill_note": "Selected enacted Wisconsin measures to track during implementation. Dates are official publication dates.",
        "votes": sorted(votes, key=lambda vote: vote["date"], reverse=True),
        "sources": [
            {"label": "Wisconsin Legislature bill histories", "url": f"{ROOT}/proposals"},
            {"label": "Wisconsin Assembly named roll calls", "url": f"{ROOT}/related/votes/assembly"},
            {"label": "Wisconsin Senate named roll calls", "url": f"{ROOT}/related/votes/senate"},
        ],
    }
    args.output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(bills)} bills, {len(votes)} roll calls, {sum(len(v['choices']) for v in votes)} matched choices")


if __name__ == "__main__":
    main()
