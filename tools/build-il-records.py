"""Build the Illinois records sample from saved ILGA bill pages and named roll call rows."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata

BILL_ROOT = "https://ftp.ilga.gov/Legislation/104/BillStatus/HTML/"
WATCH = {
    "HB0111": ("FY 2027 state budget", "The House last placed the governor's item veto on its calendar."),
    "SB2715": ("Open Meetings Act and statewide associations", "Both chambers passed the bill."),
    "HB1927": ("Conservation and open space funding", "The Senate last placed the bill on its third reading calendar."),
    "HB4950": ("Real estate laws", "The House last placed Senate amendments 1 and 2 on its concurrence calendar."),
    "SB4237": ("Professional regulation and criminal records checks", "The Senate referred the bill to Assignments."),
}
CHOICES = {"Y": "Yea", "N": "Nay", "P": "Present", "E": "Excused", "NV": "Not Voting", "A": "Absent"}
ALIASES = {"Mr. Speaker": "Chris Welch", "Mr. President": "Don Harmon", "Harris, E.": "Erica Harriss", "Williams,Jawaharial": "Omar Williams"}
ROLLS = {"HB4676", "SB3006", "HB0111", "HB4418", "SB0939", "SB3798", "HB4438"}


def normalized(name):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


def bill_url(bill):
    return BILL_ROOT + "10400" + bill + ".html"


def action_date(page):
    match = re.search(r"Last Action</h5>.*?<span\s+class=\"fw-bold\">\s*(\d+/\d+/\d{4})", page, re.S)
    return datetime.strptime(match[1], "%m/%d/%Y").date().isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("roster", type=Path)
    parser.add_argument("name_csv", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checked-at", required=True)
    args = parser.parse_args()
    roster = json.loads(args.roster.read_text())["people"]
    with args.name_csv.open() as file:
        name_info = {r["id"]: r for r in csv.DictReader(file)}
    members = defaultdict(set)
    by_fullname = {}
    for p in roster:
        n = name_info[p["id"]]
        family = n["family_name"]
        given = n["given_name"]
        variants = [family]
        if given:
            variants.extend([family + "," + given.split()[0], family + "," + given[0]])
        for variant in variants:
            members[p["chamber"], normalized(variant)].add(p["id"])
        by_fullname[p["chamber"], p["name"]] = p["id"]
    bills = []
    for bill, (title, status) in WATCH.items():
        page = (args.sources / (bill + ".html")).read_text()
        date = action_date(page)
        if date > args.checked_at:
            raise ValueError(f"Future status date for {bill}")
        bills.append({"id": re.sub(r"(?<=\D)0+", "", bill),
                      "title": title, "status": status, "action_date": date,
                      "url": bill_url(bill), "source_url": bill_url(bill)})
    votes = []
    for roll in json.loads((args.sources / "vote-rows-expanded.json").read_text()):
        if roll["bill"] not in ROLLS:
            continue
        tally = Counter(code for code, _ in roll["rows"])
        if [tally[code] for code in ["Y", "N", "P"]] != roll["t"]:
            raise ValueError(f"Tally mismatch for {roll['bill']}")
        choices = {}
        unmatched = []
        for code, raw_name in roll["rows"]:
            raw_name = unescape(raw_name)
            if raw_name in ALIASES:
                key = by_fullname[roll["chamber"], ALIASES[raw_name]]
            else:
                matches = members[roll["chamber"], normalized(raw_name)]
                if len(matches) != 1:
                    unmatched.append(raw_name)
                    continue
                key = next(iter(matches))
            if key in choices:
                raise ValueError(f"Duplicate match to {key} for {roll['bill']}")
            choices[key] = CHOICES[code]
        if unmatched:
            print(roll["bill"], "unmatched:", unmatched)
        votes.append({
            "id": roll["bill"] + "-" + roll["chamber"],
            "title": roll["title"] + ", third reading",
            "date": roll["date"],
            "chamber": roll["chamber"], "url": roll["u"], "bill_url": bill_url(roll["bill"]),
            "choices": choices,
            "official_counts": {CHOICES[c]: tally[c] for c in ["Y", "N", "P"]},
            "unmatched": unmatched,
        })
    data = {"checked_at": args.checked_at, "bills": bills,
            "bill_note": "Selected Illinois bills with November 2026 actions. A calendar placement does not confirm a future vote date.",
            "votes": sorted(votes, key=lambda record: record["date"], reverse=True),
            "sources": [
                {"label": "Illinois General Assembly bill status files", "url": BILL_ROOT},
                {"label": "Illinois House schedules", "url": "https://www.ilga.gov/House/Schedules"},
                {"label": "Illinois Senate schedules", "url": "https://www.ilga.gov/Senate/Schedules"},
            ]}
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(bills)} bills, {len(votes)} roll calls, {sum(len(v['choices']) for v in votes)} matched choices")


if __name__ == "__main__":
    main()
