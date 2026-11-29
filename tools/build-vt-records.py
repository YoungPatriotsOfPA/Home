"""Build the Vermont explorer from downloaded official 2025–26 session records."""

import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://legislature.vermont.gov/"
BILLS = {
    "H.951": ("State budget", "Signed as Act 144. Follow fiscal year 2027 implementation.", "2026-06-16"),
    "H.955": ("Education system changes", "Signed as Act 170. Follow education restructuring.", "2026-06-18"),
    "H.949": ("Property tax and education finance", "Signed as Act 169. Follow tax and school funding changes.", "2026-06-18"),
    "S.71": ("Consumer data privacy and online surveillance", "Signed as Act 145. Follow implementation.", "2026-06-16"),
    "S.190": ("Reference-based health care pricing", "Vetoed. Watch for a new proposal in the next biennium.", "2026-06-16"),
    "S.193": ("Forensic facility for people in the criminal justice system", "Signed as Act 147. Follow implementation.", "2026-06-16"),
    "S.313": ("Career and technical education", "Signed as Act 177. Follow implementation.", "2026-06-18"),
}


def normalize(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def read_rows(cache, name):
    return json.loads((cache / name).read_text())["data"]


def field(html, label):
    value = re.search(rf"<dt>{label}</dt>\s*<dd>(.*?)</dd>", html, re.S)[1]
    return " ".join(unescape(re.sub(r"<[^>]+>", "", value)).split())


def member_ids(cache):
    people = json.loads((ROOT / "state-directory/vt.json").read_text())["people"]
    active = {row["PersonID"]: row for row in read_rows(cache, "members") if not row["TerminationReason"]}
    result = {}
    for person in people:
        chamber = "H" if person["chamber"] == "lower" else "S"
        official_id = re.search(r"/people/single/\d+/(\d+)", person.get("profile", ""))
        if official_id and official_id[1] in active and active[official_id[1]]["PersonTypeID"] == chamber:
            options = [official_id[1]]
        else:
            options = [
                identity for identity, row in active.items()
                if row["PersonTypeID"] == chamber
                and normalize(row["District"].removesuffix(" District")) == normalize(person["district"])
                and normalize(row["LastName"].split()[-1]) == normalize(person["name"].split()[-1])
            ]
        if len(options) != 1 or options[0] in result:
            raise ValueError(f"Ambiguous Vermont roster match: {person['name']}")
        result[options[0]] = person["id"]
    if len(active) != len(result):
        raise ValueError("Vermont official and atlas roster sizes differ")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--checked", required=True)
    args = parser.parse_args()
    identities = member_ids(args.cache)
    bill_list = [
        {"id": bill, "title": title, "status": status, "action_date": action_date,
         "url": SITE + "bill/status/2026/" + bill}
        for bill, (title, status, action_date) in BILLS.items()
    ]
    votes = []
    for summary in sorted(args.cache.glob("roll-*")):
        bill = summary.name.removeprefix("roll-")
        for vote in read_rows(args.cache, summary.name):
            key = vote["VoteHeaderID"]
            header = args.cache / ("header-" + key)
            detail = args.cache / ("vote-" + key)
            if not header.is_file() or not detail.is_file():
                continue
            html = header.read_text()
            choice_rows = read_rows(args.cache, detail.name)
            totals = Counter(row["MemberVote"] for row in choice_rows)
            for choice, label in [("Yea", "Total Yes"), ("Nay", "Total No"), ("Absent", "Total Absent")]:
                if totals[choice] != int(field(html, label)):
                    raise ValueError(f"Vermont roll call {key} disagrees on {choice}")
            votes.append({
                "id": "vt-" + key,
                "title": bill + " · " + field(html, "Question"),
                "date": datetime.strptime(vote["StatusDate"], "%m/%d/%Y").date().isoformat(),
                "chamber": {"H": "lower", "S": "upper"}[vote["ChamberCode"]],
                "url": SITE + "bill/roll-call/2026/" + key,
                "bill_url": SITE + "bill/status/2026/" + bill,
                "choices": {identities[row["PersonID"]]: row["MemberVote"] for row in choice_rows
                            if row["PersonID"] in identities},
            })
    if not any(vote["chamber"] == "upper" for vote in votes) or not any(vote["chamber"] == "lower" for vote in votes):
        raise ValueError("Expected named roll calls in both chambers")
    votes.sort(key=lambda vote: vote["date"], reverse=True)
    result = {
        "checked_at": args.checked,
        "bill_note": "The Vermont watchlist follows implementation or possible refiling of selected 2025–2026 measures. Bill status checked Nov 28, 2026.",
        "bills": bill_list,
        "votes": votes,
        "sources": [
            {"label": "Vermont General Assembly member directory", "url": SITE + "people/all/2026"},
            {"label": "Bills passed by chamber", "url": SITE + "bill/passed/2026"},
            {"label": "Official 2026 House roll call book", "url": SITE + "assets/Clerk-of-the-House-Documents/Roll-Call-Books/2026-House-Roll-Call-Book.pdf"},
        ],
    }
    (ROOT / "state-directory/vt-records.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(len(bill_list), "bills,", len(votes), "roll calls,", sum(len(vote["choices"]) for vote in votes), "matched choices")


if __name__ == "__main__":
    main()
