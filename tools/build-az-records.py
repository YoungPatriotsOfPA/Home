"""Build Arizona prefiled measures and floor records from saved official UI feeds."""

import argparse
from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path
import unicodedata
from urllib.parse import urlencode

BASE = "https://apps.azleg.gov"
PREFILES = {
    "SB1001": "Permanent early voting list",
    "SB1002": "Turquoise Alert rules for runaways",
    "SB1003": "Data use by license plate readers",
    "SB1004": "Pricing for vacation and short-term rentals",
    "SB1005": "Repeal of restrictions on drug testing paraphernalia",
}
VOTE_BILLS = {
    "HB4164": "Local government budget measures",
    "SB1847": "General appropriations for 2026–2027",
    "SB1687": "Empowerment scholarship account administration",
    "HB2457": "Public utility plant construction and colocation",
    "SCR1032": "Educator salaries and school reporting",
}
CHAMBER = {"H": "lower", "S": "upper"}
ALIASES = {
    2318: "Alex Kolodin",
    2322: "Chris Mathis",
    2326: "Quang Nguyen",
    2346: "Betty Villegas",
    2388: "Tim Dunn",
    2377: "Mitzi Epstein",
    2378: "Dave Farnsworth",
    2381: "Sally Gonzales",
    2398: "Vince Leach",
    2396: "T.J. Shope",
}
EXCLUDED = {
    2299: "Joseph Chaplik",
    2321: "David Marshall, Sr.",
}
VOTES = {
    "Y": ("Yea", "Ayes"),
    "N": ("Nay", "Nays"),
    "NV": ("Not voting", "NotVoting"),
    "V": ("Vacant", "Vacant"),
    "A": ("Absent", "Absent"),
    "E": ("Excused", "Excused"),
    "P": ("Present", "Present"),
}


def normal(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if c.isascii() and c.isalnum())


def read(cache, name):
    return json.loads((cache / name).read_text())


def bill_url(bill_id, session):
    return f"{BASE}/BillStatus/BillOverview/{bill_id}?SessionId={session}"


def get_api(endpoint, **parameters):
    return f"{BASE}/api/{endpoint}/?{urlencode(parameters)}"


def prefiles(cache, checked):
    bills = []
    for number, title in PREFILES.items():
        bill = read(cache, "bill-" + number)
        timeline = read(cache, "overview-" + number)
        filed = datetime.strptime(bill["DateIntroduced"], "%m/%d/%Y").date()
        if bill["Session"] != "1R" or bill["Number"] != number or timeline or filed > checked:
            raise ValueError(f"{number} is no longer a new prefile in the source")
        bills.append({
            "id": number, "title": title,
            "action_date": filed.isoformat(),
            "status": "Prefiled for the 58th Legislature, First Regular Session. No floor vote is listed.",
            "url": bill_url(bill["BillId"], 131),
            "source_url": get_api("Bill", billNumber=number, sessionId=131, legislativeBody=number[0]),
        })
    return bills


def roll_calls(cache, people, checked):
    by_name = {(row["chamber"], normal(row["name"])): row["id"] for row in people}
    if len(by_name) != len(people):
        raise ValueError("Arizona roster includes an ambiguous member name")
    records = []
    for number, title in VOTE_BILLS.items():
        for action in read(cache, "overview-" + number):
            if action["DateType"] != "THIRD":
                continue
            entry = action["BillStatusActionId"]
            chamber = CHAMBER[action["Body"]]
            voted = date.fromisoformat(action["SortedDate"][:10])
            if voted > checked:
                raise ValueError(f"Future Arizona vote {entry}")
            floor = read(cache, f"vote-{entry}")
            if len(floor) != 1 or floor[0]["CommitteeShortName"] != "THIRD":
                raise ValueError(f"Expected one official Third Reading record for {entry}")
            floor = floor[0]
            named = floor["Votes"]
            tally = Counter(row["Vote"] for row in named)
            if tally.keys() - VOTES.keys():
                raise ValueError(f"Unrecognized official choice: {tally}")
            for symbol, (_, key) in VOTES.items():
                if tally[symbol] != (floor[key] or 0):
                    raise ValueError(f"{entry} {key} disagree: {tally[symbol]} vs {floor[key]}")
            official_ids = {row["LegislatorId"] for row in named}
            if len(official_ids) != len(named) or len(named) != (60 if chamber == "lower" else 30):
                raise ValueError(f"{entry} incomplete official recorded choices")
            choices = {}
            excluded = []
            for vote in named:
                identity = vote["LegislatorId"]
                member = vote["Legislator"]
                if CHAMBER[member["Body"]] != chamber:
                    raise ValueError(f"{entry} chamber mismatch for {identity}")
                choice = VOTES[vote["Vote"]][0]
                if identity in EXCLUDED:
                    if member["FullName"] != EXCLUDED[identity]:
                        raise ValueError(f"{entry} unexpected name for excluded ID {identity}")
                    excluded.append({"name": member["FullName"], "choice": choice})
                    continue
                name = ALIASES.get(identity, member["FullName"])
                key = by_name.get((chamber, normal(name)))
                if not key or key in choices or choice == "Vacant":
                    raise ValueError(f"{entry} unmatched or vacant member {name}")
                choices[key] = choice
            status = {"PASSED": "passed", "FAILED": "failed"}[action["Action"]]
            records.append({
                "id": f"az-57R2-{entry}",
                "title": f"{number} · {title} · Third reading ({status})",
                "chamber": chamber, "date": voted.isoformat(),
                "url": bill_url(action["BillStatusId"], 130),
                "source_url": get_api("BillStatusFloorAction", billStatusId=action["BillStatusId"], billStatusActionId=entry, includeVotes="true"),
                "choices": choices,
                "official_tally": {VOTES[symbol][0]: count for symbol, count in tally.items()},
                "unmatched_vote_labels": excluded,
            })
    return sorted(records, key=lambda row: (row["date"], row["id"]), reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("roster", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checked-at", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    bills = prefiles(args.cache, args.checked_at)
    votes = roll_calls(args.cache, json.loads(args.roster.read_text())["people"], args.checked_at)
    output = {
        "checked_at": args.checked_at.isoformat(),
        "bill_note": "These five 2027 Senate proposals are prefiled. Arizona’s 2026 regular session adjourned in June. Use the linked official pages to check for later referrals, hearings, or votes.",
        "bills": bills, "votes": votes,
        "sources": [
            {"label": "Arizona Legislature bill status", "url": f"{BASE}/BillStatus/BillOverview"},
            {"label": "Arizona legislative session summaries", "url": "https://www.azleg.gov/session-summaries/"},
        ],
    }
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(bills)} bills; {len(votes)} roll calls; {sum(len(v['choices']) for v in votes)} matched choices, {sum(len(v['unmatched_vote_labels']) for v in votes)} unmatched official rows")


if __name__ == "__main__":
    main()
