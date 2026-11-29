"""Build selected North Carolina roll calls from official transcript HTML."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata

BASE = "https://www.ncleg.gov/"
HOUSE_CAL = "https://calendars.ncleg.gov/CalendarDoc/2025/10029/House%20Calendar"
SENATE_CAL = "https://calendars.ncleg.gov/CalendarDoc/2025/10028/Senate%20Calendar"
BILLS = {
    "S50": ("SB 50", "Freedom to Carry NC", "2025-06-20", "2026-04-21"),
    "H437": ("HB 437", "Drug-free zones and unauthorized public camping", "2026-07-08", "2026-08-04"),
    "H377": ("HB 377", "2026 court changes", "2026-08-17", "2026-09-02"),
    "H958": ("HB 958", "Election law changes", "2026-08-17", "2026-09-02"),
}
CHOICES = {"Ayes": "Yea", "Noes": "Nay", "Not Voting": "Not voting",
           "Excused Absence": "Excused absence", "Excused Vote": "Excused vote"}
CASES = {
    "C RPT Adoption": "Conference report adoption",
    "R3 Ruled Mat'l C RPT Adoption": "Conference report adoption, third reading",
    "M11 Concur": "Concurrence",
    "Conference Rpt Motion 8 To Adopt": "Motion to adopt the conference report",
    "Conference Report Motion 8 To Adopt": "Motion to adopt the conference report",
}


def plain(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def words(text):
    value = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    value = re.sub(r"\([^()]+\)", "", value)
    return tuple(s for s in re.findall("[a-z]+", value) if s not in {"jr", "sr", "ii", "iii", "iv"})


def find_member(name, party, people):
    key = words(name)
    if not key:
        return None

    def aliases(person):
        n = words(person["name"])
        if len(n) < 2:
            return {n}
        return {n, n[1:], n[-1:], (n[0][0], n[-1]), (n[0], n[-1]),
                (n[0], n[1][0], n[-1]) if len(n) > 2 else n}

    matches = [p for p in people if key in aliases(p)]
    if len(matches) == 1:
        return matches[0]
    same_party = [p for p in matches if p["party"] == party]
    return same_party[0] if len(same_party) == 1 else None


def make_vote(path, roster):
    chamber, number = re.fullmatch(r"nc-RCV-([HS])(\d+)", path.name).groups()
    html = path.read_text()
    title = re.search(r'<a href="/BillLookup/2025/([A-Z]+[0-9]+)">([^<]+)</a>:</span>(.*?)</div>', html, re.S)
    bill, number_label, topic = title.groups()
    source = BASE + "Legislation/Votes/RollCallVoteTranscript/2025/" + chamber + "/" + number
    action = plain(re.search(r'Vote:</span>(.*?)</div>', html, re.S)[1])
    moment = re.search(r'Time:</span>\s*(\d+/\d+/\d{4})', html)[1]
    day = datetime.strptime(moment, "%m/%d/%Y").date().isoformat()
    normalized_chamber = "lower" if chamber == "H" else "upper"
    people = [p for p in roster if p["chamber"] == normalized_chamber]
    choices = {}
    totals = Counter()
    missing = []
    seen = set()
    groups = re.findall(r'<span class="fw-bold">([^<]+?) \(([^()]+)\)</span></div>\s*<div class="col-12">(.*?)</div>', html, re.S)
    assert groups, source
    for label, raw_party, entries in groups:
        if label not in CHOICES:
            raise ValueError(f"{source}: unknown vote category {label}")
        party = {"Democrat": "Democratic", "Unaffiliated": "Independent"}.get(raw_party, raw_party)
        names = [plain(entry) for entry in entries.split("; ") if plain(entry) not in ("None", "")]
        totals[label] += len(names)
        for name in names:
            assert (name, raw_party) not in seen, (source, name)
            seen.add((name, raw_party))
            person = find_member(name, party, people)
            if person:
                assert person["id"] not in choices, (source, name)
                choices[person["id"]] = CHOICES[label]
            else:
                missing.append((name, raw_party, label))

    for label in CHOICES:
        published = int(re.search(rf'>{label}:</span>\s*(\d+)', html)[1])
        assert totals[label] == published, (source, label, totals[label], published)

    vote = {
        "id": f"nc-2025-{chamber}-{number}",
        "title": f"{number_label} · {plain(topic).rstrip('.')} · {CASES.get(action, action)}",
        "date": day, "chamber": normalized_chamber, "url": source,
        "bill_url": BASE + "BillLookUp/2025/" + bill,
        "choices": choices,
    }
    return vote, missing, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Directory containing nc-RCV-{chamber}{number} official transcript files")
    parser.add_argument("roster", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checked-at", default="2026-11-29")
    args = parser.parse_args()
    people = json.loads(args.roster.read_text())["people"]
    bills = []
    for key, (number, title, veto_date, calendar_action_date) in BILLS.items():
        record = (args.input / ("nc-bill-" + key)).read_text()
        date_formatted = datetime.fromisoformat(veto_date).strftime("%m/%d/%Y")
        assert f"Vetoed {date_formatted}" in record, key
        target = datetime.fromisoformat(calendar_action_date).strftime("%m/%d/%Y")
        action = re.search(r'col-7 col-md-2 pe-0">(\d+/\d+/\d{4})</div>(?:(?!col-7 col-md-2 pe-0).)*Placed On Cal For ' + target, record, re.S)
        assert action, key
        action_date = datetime.strptime(action[1], "%m/%d/%Y").date().isoformat()
        bills.append({"id": number, "title": title, "action_date": action_date,
                      "status": f"Governor vetoed {datetime.fromisoformat(veto_date).strftime('%b %d, %Y')}. Listed for reconsideration on the Nov 30 House calendar.",
                      "url": BASE + "BillLookUp/2025/" + key, "source_url": HOUSE_CAL})

    votes = []
    missing_groups = Counter()
    listed = 0
    for path in sorted(args.input.glob("nc-RCV-*")):
        vote, missing, tallies = make_vote(path, people)
        listed += sum(tallies.values())
        votes.append(vote)
        missing_groups.update((vote["chamber"], name, party) for name, party, _ in missing)

    votes.sort(key=lambda v: (v["date"], v["id"]), reverse=True)
    snapshot = {"checked_at": args.checked_at,
                "bill_note": "The official Nov 30 House calendar lists four vetoed bills for reconsideration. Check the current calendar for changes.",
                "bills": bills, "votes": votes, "sources": [
                    {"label": "Nov 30, 2026 House calendar", "url": HOUSE_CAL},
                    {"label": "Nov 30, 2026 Senate calendar", "url": SENATE_CAL},
                    {"label": "House roll call vote history", "url": BASE + "Legislation/Votes/RollCallVoteHistory/2025/H"},
                    {"label": "Senate roll call vote history", "url": BASE + "Legislation/Votes/RollCallVoteHistory/2025/S"},
                ]}
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(bills)} bills, {len(votes)} roll calls, {sum(len(v['choices']) for v in votes)} of {listed} choices matched")
    print("Historical choices excluded from current-roster mappings:", missing_groups)


if __name__ == "__main__":
    main()
