"""Build Colorado records from saved official floor vote pages and the LLS digest."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata

SITE = "https://leg.colorado.gov"
DIGEST = "https://content.leg.colorado.gov/sites/default/files/digest2026-accessible.pdf"
VOTES = {
    "28809": "votes-28809", "29099": "votes-29099", "29127": "bill_votes-29127.html",
    "29128": "votes-29128", "29393": "votes-29393", "29916": "votes-29916", "29920": "votes-29920",
}
WATCH = [
    ("HB26-1010", "Older adult workforce support", "2026-06-02", 318,
     "The digest lists provisions that take effect January 1, 2027."),
    ("HB26-1009", "Domestic violence lethality assessment", "2026-06-03", 336,
     "Follow the peace officer assessment and mandatory training rollout."),
    ("HB26-1276", "Safety protections for immigrants", "2026-06-04", 371,
     "Follow immigration detention facility inspection and reporting requirements."),
    ("HB26-1312", "Peace officer standards and training board", "2026-06-03", 367,
     "Follow changes to board membership and academy training standards."),
    ("HB26-1333", "Fiscal year 2026–27 legislative appropriations", "2026-05-04", 411,
     "Follow implementation of the legislative department budget."),
]
ALIASES = {
    "Gonzalez R.": "Ryan Gonzalez", "Gonzales J.": "Julie Gonzales",
    "Stewart K.": "Katie Stewart", "Stewart R.": "Rebekah Stewart",
    "Winter T.": "Ty Winter", "Pelton B.": "Byron Pelton", "Pelton R.": "Rod Pelton",
    "Zamora Wilson": "Lynda Zamora Wilson", "Garcia Sander": "Lori Garcia Sander",
}
# These source labels were checked against the 2026 session member pages.
FORMER = {"Garcia", "Rutinel"}
CHOICES = {"Yes": "Yea", "No": "Nay", "Absent": "Absent", "Excused": "Excused"}
ROW = re.compile(
    r'<tr role="row">\s*<td>([^<]+)</td>\s*<td class="text-right">'
    r'(?:(?!</tr>)[\s\S])*?<span class="vote-tag [^"]+">\s*([^<]+)</span>'
)


def norm(value):
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().casefold()


def text_field(html, label):
    return unescape(re.search(rf'data-label="{label}">\s*<span>([^<]+)', html)[1]).strip()


def parse_vote(key, html, names):
    body = html.split('<div class=\'bill-votes\'>', 1)[1]
    chamber = "upper" if "Votes by Senate member" in body else "lower"
    bill = re.search(r"<div class='tag-heading-white'>\s*([A-Z]+26-\d+)", body)[1]
    title = unescape(re.search(r"<h2>([^<]+)</h2>", body)[1]).strip()
    rows = [(unescape(name).strip(), vote.strip()) for name, vote in ROW.findall(body)]
    if len(set(name for name, _ in rows)) != len(rows):
        raise ValueError(f"Duplicate Colorado vote labels {key}")
    parsed = Counter(vote for name, vote in rows if name != "President")
    reported = {vote: int(count) for vote, count in re.findall(r'<div class="count-tag ([^"]+)">\s*(\d+)', body)}
    if not rows or any(parsed[vote] != reported.get(vote, 0) for vote in CHOICES):
        raise ValueError(f"Colorado roll call {key} disagrees with the published tally")
    if chamber == "upper" and dict(rows).get("President") != dict(rows).get("Coleman"):
        raise ValueError(f"Unexpected presiding officer duplicate in {key}")
    choices = {}
    unmatched = []
    for name, value in rows:
        if name == "President":
            continue
        if chamber == "lower" and name in FORMER:
            unmatched.append(name)
            continue
        substantive_name = ALIASES.get(name)
        matches = names.get((chamber, norm(substantive_name or name)), [])
        if len(matches) != 1 or matches[0] in choices:
            raise ValueError(f"Unsafe Colorado join {key}: {name}, {matches}")
        choices[matches[0]] = CHOICES[value]
    motion = text_field(body, "Motion")
    stage = text_field(body, "Calendar")
    date = datetime.strptime(text_field(body, "Voted on").split()[0], "%m/%d/%Y").date().isoformat()
    return {
        "id": "co-" + key, "title": f"{bill} · {title} · {stage}: {motion}",
        "date": date, "chamber": chamber, "url": f"{SITE}/bill_votes/{key}",
        "bill_url": f"{SITE}/bills/{bill}", "choices": choices,
        "official_tally": {CHOICES[value]: reported.get(value, 0) for value in CHOICES},
        "unmatched_vote_labels": unmatched,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--roster", type=Path, default=Path(__file__).resolve().parents[1] / "state-directory/co.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checked", required=True)
    args = parser.parse_args()
    roster = json.loads(args.roster.read_text())["people"]
    names = defaultdict(list)
    for person in roster:
        for label in {person["name"], person["name"].split()[-1]}:
            names[(person["chamber"], norm(label))].append(person["id"])
    votes = [parse_vote(key, (args.cache / filename).read_text(), names) for key, filename in VOTES.items()]
    bills = [
        {"id": bill, "title": title, "status": f"Approved as Chapter {chapter}. {detail}",
         "action_date": date, "url": SITE + "/bills/" + bill, "source_url": DIGEST}
        for bill, title, date, chapter, detail in WATCH
    ]
    result = {
        "checked_at": args.checked,
        "bill_note": "These Colorado watch items track implementation of selected 2026 laws. The digest and official bill pages show the enacted text and effective dates.",
        "bills": bills, "votes": sorted(votes, key=lambda vote: vote["date"], reverse=True),
        "sources": [
            {"label": "Colorado enacted bill digest", "url": DIGEST},
            {"label": "Colorado bill search", "url": SITE + "/bills/bill-search"},
            {"label": "Colorado General Assembly roster", "url": SITE + "/legislators"},
        ],
    }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(bills)} watch items, {len(votes)} roll calls, {sum(len(v['choices']) for v in votes)} current member choices")


if __name__ == "__main__":
    main()
