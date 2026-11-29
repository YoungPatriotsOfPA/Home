"""Build Texas watch bills and roll calls from official filing lists and journal text."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata

BASE = "https://capitol.texas.gov/"
BILL_LINK = BASE + "BillLookup/History.aspx?LegSess={}&Bill={}"
FILED_LINK = BASE + "Reports/Report.aspx?ID={}filed&LegSess=90R"
WATCH = {
    "HB1285": "Residential sellers’ disclosures about flooding",
    "HB1286": "Study of mold in housing developments receiving state support",
    "HB1278": "Third-grade reading proficiency and promotion",
    "HB1273": "Data center siting, permits, and local elections",
    "HB1262": "Proof of groundwater supply for certain subdivisions",
    "SB476": "Discrimination involving the federal drug discount program",
    "SB472": "Funding for paid career and technical education internships",
    "SB464": "School nurse staffing notifications",
    "SB445": "Continuing education for county election officers",
}
HOUSE = (
    ("SB1", "Biennial budget", "h42", "89RDAY42FINAL.PDF", 282, 154, "2025-04-11"),
    ("HB150", "Establishing Texas Cyber Command", "h45", "89RDAY45FINAL.PDF", 7, 215, "2025-04-16"),
    ("SB2", "Education savings accounts", "h46", "89RDAY46FINAL.PDF", 9, 300, "2025-04-17"),
    ("HB2", "Public education and school finance", "h46", "89RDAY46FINAL.PDF", 12, 303, "2025-04-17"),
    ("SB4", "School property tax homestead exemption", "h69", "89RDAY69FINAL.PDF", 4, 3116, "2025-05-21"),
    ("SB8", "Sheriff agreements with U.S. Immigration and Customs Enforcement", "h73", "89RDAY73FINAL.PDF", 4, 3502, "2025-05-25"),
)
SENATE = (
    ("SB8", "Sheriff agreements with U.S. Immigration and Customs Enforcement",
     "s0401", "89RSJ04-01-F.PDF", 5, "2025-04-01", "SENATE BILL 8 ON THIRD READING", "Third reading and passage", True),
    ("SB2", "Education savings accounts", "s0424", "89RSJ04-24-F.PDF", 24, "2025-04-24",
     "Question: Shall the Senate concur in the House amendments to SB 2?", "Concurrence in House amendments", False),
    ("HB3441", "Vaccine manufacturer advertising liability", "s0527", "89RSJ05-27-F.PDF", 65,
     "2025-05-27", "HOUSE BILL 3441 ON THIRD READING", "Third reading and passage", False),
)
HOUSE_LABELS = {
    "Yeas": "Yea", "Nays": "Nay", "Present, not voting": "Present, not voting",
    "Absent": "Absent", "Absent, Excused": "Excused absence",
    "Absent, Excused, Committee Meeting": "Excused absence",
}


def norm(text):
    clean = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z]+", clean))


def member_map(people, aliases=None):
    """Build unique expansions of journal last names and initials for the current roster."""
    alternatives = {}
    for person in people:
        words = norm(person["name"]).split()
        name = " ".join(words)
        variants = {name}
        for i in range(1, len(words)):
            surname = " ".join(words[i:])
            variants.update({surname, f"{surname} {words[0][0]}", f"{words[0][0]} {surname}"})
        for variant in variants:
            alternatives.setdefault(variant, {})[person["id"]] = person
    result = {variant: next(iter(members)) for variant, members in alternatives.items() if len(members) == 1}
    for alias, name in (aliases or {}).items():
        result[norm(alias)] = next(p["id"] for p in people if p["name"] == name)
    return result


def bind(choices, lookup, unmatched):
    result = {}
    for name, choice in choices:
        token = norm(re.sub(r"\(C\)$", "", name))
        if token not in lookup:
            unmatched[name] += 1
            continue
        assert lookup[token] not in result, (name, choices)
        result[lookup[token]] = choice
    return result


def house_record(folder, definition, lookup, unmatched):
    bill, title, local, filename, pageno, ref, day = definition
    text = (folder / f"journals/{local}.txt").read_text()
    # Journals repeat a header at the start of every PDF page.
    text = re.sub(r"\f[^\n]*\n", "\n", text)
    header = re.search(rf"\(Record {ref}\):\s*(\d+) Yeas,\s*(\d+)\s*Nays,\s*(\d+) Present, not\s+voting\.", text)
    body = text[header.end():]
    # Full names such as "González, J." have periods too. Capture each group by its
    # beginning and end at the next text block, rather than stopping on punctuation.
    tail = re.search(r"(?m)^\s*(?:STATEMENTS? OF VOTE|REASONS? FOR VOTE|The chair|[HS]B \d+ ON |MAJOR STATE CALENDAR|THIRD READING)", body)
    if tail:
        body = body[:tail.start()]
    names = []
    for label in HOUSE_LABELS:
        expr = (r"(?m)^ +" + re.escape(label)
                + r" — ([\s\S]*?)(?=\n\s*(?:(?:Yeas|Nays|Absent(?:, Excused(?:, Committee Meeting)?)?|Present, not voting) — |[A-Z][A-Z ]{6,}\n|The chair|\Z))")
        match = re.search(expr, body)
        if match:
            pieces = [re.sub(r"\s+", " ", item).strip().rstrip(".") for item in match[1].split(";")]
            names += [(name, HOUSE_LABELS[label]) for name in pieces if name]
    tally = Counter(choice for _, choice in names)
    assert tuple(tally[label] for label in ("Yea", "Nay", "Present, not voting")) == tuple(map(int, header.groups())), (bill, tally)
    source = f"https://journals.house.texas.gov/hjrnl/89r/pdf/{filename}#page={pageno}"
    return {"id": f"tx-89R-H-{ref}", "title": f"{bill} · {title} · Third reading and passage",
            "chamber": "lower", "date": day, "url": source, "bill_url": BILL_LINK.format("89R", bill),
            "choices": bind(names, lookup, unmatched)}, len(names)


def senate_record(folder, definition, lookup, unmatched):
    bill, title, local, filename, pageno, day, heading, motion, previous = definition
    text = (folder / f"journals/{local}.txt").read_text().split(heading, 1)[1]
    marks = list(re.finditer(r"following vote:iiYeasi(\d+),\s*Naysi(\d+)\.", text))
    if previous:
        assert "Same as previous roll call" in text[marks[1].end():marks[1].end()+45]
        assert marks[0].groups() == marks[1].groups()
    mark = marks[0] if previous or motion.startswith("Concurrence") else marks[1]
    block = text[mark.end():]
    ayes = re.search(r"Yeas:ii([\s\S]*?)\.\s*\n", block)[1]
    noes = re.search(r"Nays:ii([\s\S]*?)\.\s*\n", block)[1]
    names = [(re.sub(r"\s+", " ", name).strip(), vote)
             for group, vote in ((ayes, "Yea"), (noes, "Nay")) for name in group.split(",")]
    tally = Counter(choice for _, choice in names)
    assert (tally["Yea"], tally["Nay"]) == tuple(map(int, mark.groups())), (bill, tally)
    return {"id": f"tx-89R-S-{bill}-{day}", "title": f"{bill} · {title} · {motion}", "chamber": "upper",
            "date": day, "url": f"https://journals.senate.texas.gov/sjrnl/89r/pdf/{filename}#page={pageno}",
            "bill_url": BILL_LINK.format("89R", bill), "choices": bind(names, lookup, unmatched)}, len(names)


def main():
    args_parser = argparse.ArgumentParser(description=__doc__)
    args_parser.add_argument("input", type=Path)
    args_parser.add_argument("roster", type=Path)
    args_parser.add_argument("output", type=Path)
    args_parser.add_argument("--checked-at", default="2026-11-29")
    args = args_parser.parse_args()
    people = json.loads(args.roster.read_text())["people"]
    bills = []
    for number, title in WATCH.items():
        body = "house" if number.startswith("H") else "senate"
        source = (args.input / f"{body}-filed").read_text()
        card = source.split(f'LegSess=90R&amp;Bill={number}"', 1)[1][:1700]
        day = re.search(r"(\d{2}/\d{2}/\d{4}) [HS] Filed</div>", card)[1]
        bills.append({"id": number, "title": title, "status": "Prefiled for the 90th Regular Session.",
                      "action_date": datetime.strptime(day, "%m/%d/%Y").date().isoformat(),
                      "url": BILL_LINK.format("90R", number), "source_url": FILED_LINK.format(body)})

    house = [p for p in people if p["chamber"] == "lower"]
    senate = [p for p in people if p["chamber"] == "upper"]
    h_lookup = member_map(house, {
        "Mr. Speaker": "Dustin Burrows", "Leo Wilson": "Terri Leo-Wilson",
        "Wilson": "Terry Wilson", "Johnson": "Ann Johnson", "Hernandez": "Ana Hernandez",
    })
    s_lookup = member_map(senate, {"J. Hinojosa": "Chuy Hinojosa"})
    miss = Counter()
    entries = [house_record(args.input, d, h_lookup, miss) for d in HOUSE]
    entries.extend(senate_record(args.input, d, s_lookup, miss) for d in SENATE)
    votes = sorted((v for v, _ in entries), key=lambda v: v["date"], reverse=True)
    snapshot = {
        "checked_at": args.checked_at, "bills": bills, "votes": votes,
        "bill_note": "Selected prefiled bills from the official lists for the 90th Texas Legislature. Filing does not establish hearing or vote dates.",
        "sources": [
            {"label": "90th Legislature filed House bills", "url": FILED_LINK.format("house")},
            {"label": "90th Legislature filed Senate bills", "url": FILED_LINK.format("senate")},
            {"label": "Texas House journals", "url": "https://journals.house.texas.gov/"},
            {"label": "Texas Senate journals", "url": "https://journals.senate.texas.gov/"},
        ],
    }
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(bills)} bills, {len(votes)} roll calls, {sum(len(v['choices']) for v in votes)} of {sum(n for _, n in entries)} mapped choices")
    print("Journal names absent from the current site roster:", miss)


if __name__ == "__main__":
    main()
