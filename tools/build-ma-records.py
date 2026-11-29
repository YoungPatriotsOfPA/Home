#!/usr/bin/env python3
"""Build Massachusetts state records from official House PDFs and Senate roll calls."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import html
import json
from pathlib import Path
import re
import unicodedata

BASE = "https://malegislature.gov"
WATCH = {
    "H5700": ("Fiscal 2026 supplemental appropriations", "Conference committee appointed after the House disagreed with the Senate amendment and the Senate insisted on it.", "2026-11-16", "Committee of conference appointed"),
    "H5725": ("Bedford firefighter appointment age", "House passed the bill to be engrossed. The Senate placed it in the Orders of the Day for its next session.", "2026-11-25", "placed in the Orders of the Day for the next session"),
    "S3307": ("Sunscreen access in schools", "Senate passed the bill to be engrossed. Follow the House’s next action.", "2026-11-25", "Read third and passed to be engrossed"),
}
HOUSE = {
    271: ("H5699", "Closeout budget amendment 160"),
    272: ("H5699", "Closeout budget amendment 183"),
    273: ("H5699", "Closeout budget consolidated amendment A"),
    274: ("H5699", "Closeout budget consolidated amendment B"),
    275: ("H5700", "Fiscal 2026 supplemental appropriations, House engrossment"),
}
SENATE = {
    215: ("S3200", "Open Government Act amendment 17", "2026-07-30", "0730"),
    216: ("S3200", "Open Government Act amendment on public records", "2026-07-30", "0730"),
    217: ("H5469", "Open Government Act, Senate engrossment", "2026-07-30", "0730"),
    239: ("S3290", "Closeout budget amendment 76", "2026-11-05", "1105"),
    240: ("S3290", "Closeout budget amendment 122", "2026-11-05", "1105"),
    241: ("H5700", "Fiscal 2026 supplemental appropriations, Senate engrossment", "2026-11-05", "1105"),
}
HOUSE_CHOICES = {"Y": "Yea", "N": "Nay", "P": "Present", "X": "Not voting"}


def standard(value):
    value = unicodedata.normalize("NFKD", value).casefold()
    return re.sub(r"[^a-z]", "", value)


def plain(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def house_choice_lookup(people):
    last = defaultdict(list)
    for person in people:
        name = re.sub(r" (Jr\.?|Sr\.?|II|III|IV)$", "", person["name"])
        last[standard(name.split()[-1])].append(person)
    return last


def house_key(label, lookup):
    label = label.strip("* -")
    if label == "Mr. Speaker":
        label = "Mariano"
    name, _, initial = label.partition(",")
    matches = lookup[standard(name)]
    if initial:
        matches = [p for p in matches if standard(p["name"]).startswith(standard(initial))]
    return matches[0]["id"] if len(matches) == 1 else None


def house_roll(num, bill, title, cache, lookup):
    raw = (cache / f"house-{num}.txt").read_text()
    header = re.search(r"No\.\s*(\d+)\s+(\d+) YEAS\s+(\d+) NAYS\s+(\d+) N/V", raw)
    if not header or int(header[1]) != num:
        raise ValueError(f"House roll call identity mismatch: {num}")
    official = Counter({"Yea": int(header[2]), "Nay": int(header[3]), "Not voting": int(header[4])})
    vote_date = datetime.strptime(re.search(r"\b\d\d/\d\d/\d{4}\b", raw)[0], "%m/%d/%Y").date().isoformat()
    cells = list(re.finditer(r"(?:^|\s{2,})([YNPX]) +([^\n]*?)(?=\s{2,}[YNPX] +|$)", raw[header.end():].split("*=AFTER")[0], flags=re.M))
    raw_choices = [(HOUSE_CHOICES[m[1]], m[2].strip()) for m in cells]
    if Counter(choice for choice, _ in raw_choices) != official:
        raise ValueError(f"House vote totals mismatch: {num}. {Counter(choice for choice, _ in raw_choices)} vs {official}")
    choices = {}
    unmatched = []
    for choice, label in raw_choices:
        identity = house_key(label, lookup)
        if not identity:
            unmatched.append(label)
        elif identity in choices:
            raise ValueError(f"Duplicate House choice: {num}, {label}")
        else:
            choices[identity] = choice
    return {
        "id": f"H-{num}",
        "title": title,
        "date": vote_date,
        "chamber": "lower",
        "url": f"{BASE}/RollCall/194/HouseRollCall{num}.pdf",
        "bill_url": f"{BASE}/Bills/194/{bill}",
        "choices": choices,
        "official_counts": dict(official),
    }, unmatched


def senate_lookup(people):
    aliases = {
        "willbrownsberger": "williambrownsberger",
        "beccarausch": "rebeccarausch",
        "mikebarrett": "michaelbarrett",
        "mikebrady": "michaelbrady",
        "patjehlen": "patriciajehlen",
        "jocomerford": "joannecomerford",
        "mikemoore": "michaelmoore",
        "billdriscoll": "williamdriscoll",
        "jakeoliveira": "jacoboliveira",
        "jamieeldridge": "jameseldridge",
        "mikerush": "michaelrush",
    }
    result = {}
    for row in people:
        names = re.sub(r" (Jr\.?|Sr\.?|II|III|IV)$", "", row["name"]).split()
        if len(names) < 2:
            continue
        key = standard(f"{names[0]}{names[-1]}")
        result[aliases.get(key, key)] = row["id"]
    return result


def senate_roll(num, bill, title, vote_date, journal, cache, lookup):
    raw = (cache / f"senate-{num}.txt").read_text()
    if f"Roll Call #{num}" not in raw or bill[0] + "." + bill[1:] not in raw.splitlines()[2]:
        raise ValueError(f"Senate roll call identity mismatch: {num}")
    tallies, raw_choices = {}, []
    grouping = re.split(r"(?m)^ +((?:YEAS|NAYS|ABSENT OR NOT VOTING)[. −0-9]*)\s*$", raw)
    for heading, lines in zip(grouping[1::2], grouping[2::2]):
        choice = "Yea" if heading.startswith("YEAS") else "Nay" if heading.startswith("NAYS") else "Absent or not voting"
        total = re.search(r"[−–-]\s*(\d+)\.", heading + "\n" + lines)
        if not total:
            raise ValueError(f"Missing Senate tally: {num}, {heading}")
        tallies[choice] = int(total[1])
        for line in lines.splitlines():
            for cell in re.split(r"\s{2,}", line.strip()):
                name = re.sub(r"\s*[−–-]\s*\d+\.\s*$", "", cell)
                if name:
                    raw_choices.append((choice, name))
    if Counter(choice for choice, _ in raw_choices) != Counter(tallies):
        raise ValueError(f"Senate vote totals mismatch: {num}: {Counter(choice for choice, _ in raw_choices)} vs {tallies}")
    session_text = (cache / f"senate-{journal}.txt").read_text()
    session_totals = re.search(r"\(yeas\s+(\d+)\s+[-−–]\s+nays\s+(\d+)\)\s*\[Yeas and Nays No\.\s*" + str(num) + r"\]", session_text)
    if not session_totals or (int(session_totals[1]), int(session_totals[2])) != (tallies["Yea"], tallies["Nay"]):
        raise ValueError(f"Senate PDF and Journal tally mismatch: {num}")
    choices = {}
    unmatched = []
    for choice, name in raw_choices:
        family, *parts = [p.strip() for p in name.split(",")]
        given = next((p.split()[0] for p in parts if p and p not in {"Jr.", "Sr."}), "")
        member_id = lookup.get(standard(given + family))
        if not member_id:
            unmatched.append(name)
        elif member_id in choices:
            raise ValueError(f"Duplicate Senate choice: {num}, {name}")
        else:
            choices[member_id] = choice
    return {
        "id": f"S-{num}", "title": title, "date": vote_date, "chamber": "upper",
        "url": f"{BASE}/RollCall/194/SenateRollCall{num}.pdf", "bill_url": f"{BASE}/Bills/194/{bill}",
        "choices": choices, "official_counts": tallies,
    }, unmatched


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checked", required=True)
    args = parser.parse_args()
    roster = json.loads((args.repo / "state-directory" / "ma.json").read_text())["people"]
    house_roster = house_choice_lookup([row for row in roster if row["chamber"] == "lower"])
    senate_roster = senate_lookup([row for row in roster if row["chamber"] == "upper"])
    policy = []
    for bill, (title, status, action_date, phrase) in WATCH.items():
        document = (args.cache / f"{bill}.html").read_text()
        readable = plain(document)
        date_mark = datetime.fromisoformat(action_date).strftime("%m/%d/%Y").replace("/0", "/").lstrip("0")
        if not re.search(re.escape(date_mark) + r".{0,180}" + re.escape(phrase), readable):
            raise ValueError(f"Watch action not supported by bill history: {bill}")
        url = f"{BASE}/Bills/194/{bill}"
        policy.append({"id": f"{bill[0]}.{bill[1:]}", "title": title, "status": status, "action_date": action_date, "url": url, "source_url": url})
    votes = []
    for num, (bill, title) in HOUSE.items():
        record, unmatched = house_roll(num, bill, title, args.cache, house_roster)
        print(record["id"], len(record["choices"]), "unmatched", unmatched)
        votes.append(record)
    for num, (bill, title, date, journal) in SENATE.items():
        record, unmatched = senate_roll(num, bill, title, date, journal, args.cache, senate_roster)
        print(record["id"], len(record["choices"]), "unmatched", unmatched)
        votes.append(record)
    result = {
        "checked_at": args.checked,
        "bills": policy,
        "votes": sorted(votes, key=lambda r: (r["date"], r["id"]), reverse=True),
        "sources": [
            {"label": "Massachusetts conference committee matters", "url": f"{BASE}/Committees/ConferenceCommitteeMatters"},
            {"label": "Massachusetts House Journal", "url": f"{BASE}/Journal/House"},
            {"label": "Massachusetts Senate Journal", "url": f"{BASE}/Journal/Senate"},
        ],
    }
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
