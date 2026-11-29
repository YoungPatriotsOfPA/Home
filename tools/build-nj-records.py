"""Build the New Jersey explorer's selected official bills and floor votes."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
from unicodedata import normalize
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
LEGISLATURE = "https://www.njleg.state.nj.us"
SESSION = "2026"
TITLES = {
    "A1821": "Coverage for certain nonopioid prescription drugs",
    "A2007": "Domestic violence screening by obstetrical providers",
    "A3389": "Quorum rules for professional licensing boards",
    "A4835": "Pretrial detention for certain protective order violations",
    "A5254": "Jack Reid Law on harassment and bullying in schools",
    "A5439": "Outreach funding for the Working Class Families State Supplement",
    "A5441": "Certification deadlines and funding for NJ FamilyCare and SNAP",
    "S687": "Task force on climate change and property insurance",
    "S1270": "Time limits for human trafficking prosecutions and civil actions",
    "S1420": "Secondary mortgage loan payment requirements",
    "S3245": "Financial aid application requirements for high school students",
    "S3946": "Human trafficking offenses and time limits for prosecution",
    "S4880": "Grants for water infrastructure planning and design",
    "S4883": "Public notice requirements for data center developers",
    "S4887": "Limits on facial recognition in establishing probable cause",
    "S4888": "Youth advisory council on AI in education",
    "S4889": "Noise abatement for data centers",
    "S4903": "Free breakfast for all public school students",
    "S4924": "Changes to the Fair Price Protection Act",
}
WATCH = ("A5254", "A5441", "S3245", "S4880", "S4883", "S4887", "S4888", "S4889", "S4903", "S4924")
VOTES = ("A1821", "A2007", "A3389", "A4835", "A5254", "A5439", "A5441",
         "S687", "S1270", "S1420", "S3245", "S3946")
CHOICES = {"Yes": "Yea", "No": "Nay", "Not Voting": "Not voting", "Abstain": "Abstain"}
CHAMBERS = {"A": "lower", "S": "upper"}


def read_source(url, cached_file, cache):
    if cache:
        return json.loads((cache / cached_file).read_text())
    with urlopen(url, timeout=20) as response:
        return json.load(response)


def bill_url(bill):
    return f"{LEGISLATURE}/bill-search/{SESSION}/{bill}"


def endpoint(action, bill):
    return f"{LEGISLATURE}/api/billDetail/{action}/{bill}/{SESSION}"


def name_key(name):
    cleaned = re.sub(r"\bm\.\s*d\.?", "", normalize("NFKD", name).lower())
    words = re.findall(r"[a-z]+", cleaned)
    return "".join(word for word in words if word not in {"jr", "sr", "ii", "iii", "iv", "esq"})


def build(checked, cache):
    roster = json.loads((ROOT / "state-directory/nj.json").read_text())["people"]
    current = {person["id"]: person["chamber"] for person in roster}
    official, _ = read_source(f"{LEGISLATURE}/api/votingRecords", "voteRoster", cache)
    index = {}
    for member in official:
        key = "nj-" + str(member["Roster_Key"])
        if member["SessionYear"] == int(SESSION) and current.get(key) == CHAMBERS.get(member["House"]):
            name = (member["House"], name_key(member["FullName"]))
            if name in index:
                raise ValueError(f"Ambiguous official roster name: {name}")
            index[name] = key

    bills = []
    for bill in WATCH:
        history = read_source(endpoint("billHistory", bill), "hist-" + bill, cache)
        eligible = [(datetime.strptime(item["ActionDate"], "%m/%d/%Y").date().isoformat(), item)
                    for item in history]
        action_date, latest = [(date, item) for date, item in eligible if date <= checked][-1]
        bills.append({
            "id": bill, "title": TITLES[bill], "status": latest["HistoryAction"],
            "action_date": action_date, "url": bill_url(bill),
            "source_url": endpoint("billHistory", bill),
        })

    votes = []
    for bill in VOTES:
        source = endpoint("sessionVotes", bill)
        _, summaries, _, individual_rows = read_source(source, "vote-" + bill, cache)
        for summary in summaries:
            date = summary["SessionDate"][:10]
            if date > checked or summary["VoteTypeCode"] != "R" or summary["Action"] != "3RDG FINAL PASSAGE":
                continue
            house, number = summary["HouseForVotes"], summary["Sequence_Number"]
            lines = [item for item in individual_rows if
                     (item["House"], item["VoteKey"], item["SessionDate"]) ==
                     (house, number, summary["SessionDate"])]
            actual = Counter(item["Vote"] for item in lines)
            expected = {"Yes": summary["Votes_Yes"], "No": summary["Votes_No"],
                        "Not Voting": summary["Not_Voting"], "Abstain": summary["Abstains"]}
            if actual != Counter(expected):
                raise ValueError(f"Individual vote totals disagree with official summary for {bill}/{number}")
            choices = {}
            for item in lines:
                person_id = index.get((house, name_key(item["FullName"])))
                if not person_id:
                    continue
                if person_id in choices:
                    raise ValueError(f"Duplicate vote for {person_id} on {bill}/{number}")
                choices[person_id] = CHOICES[item["Vote"]]
            votes.append({
                "id": f"{bill}-{house}-{number}", "title": f"{bill} · {TITLES[bill]} (final passage)",
                "date": date, "chamber": CHAMBERS[house], "url": bill_url(bill),
                "source_url": source, "choices": choices,
            })
    votes.sort(key=lambda vote: (vote["date"], vote["id"]), reverse=True)
    return {
        "checked_at": checked,
        "bills": bills,
        "votes": votes,
        "sources": [
            {"label": "New Jersey legislative calendar", "url": LEGISLATURE + "/legislative-calendar"},
            {"label": "New Jersey bill search", "url": LEGISLATURE + "/bill-search"},
            {"label": "Official voting records by member and session", "url": LEGISLATURE + "/voting-records"},
            {"label": "Nov. 23, 2026 legislative digest", "url": "https://pub.njleg.state.nj.us/publications/legislative-digest/112326.htm"},
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checked", required=True)
    parser.add_argument("--cache", type=Path, help="Directory of previously downloaded official JSON responses")
    args = parser.parse_args()
    output = build(args.checked, args.cache)
    (ROOT / "state-directory/nj-records.json").write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
