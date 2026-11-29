"""Build Maryland's dated watch list and choices from official roll call PDFs.

Inputs are md-<house|senate>-<sequence>.txt created by pdftotext -layout using
the PDF URLs linked from Maryland General Assembly bill histories. Full roster
matching uses the current snapshot and the official 2026 session roster.
"""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://mgaleg.maryland.gov"
CHECKED_AT = "2026-11-28"
# Bill number, short title, official 2026 vote sequence numbers.
BILLS = {
    "HB 445": ("Orthoses and prostheses insurance coverage", ["house-0179", "senate-0808"]),
    "SB 276": ("Orthoses and prostheses insurance coverage", ["house-0979", "senate-0166"]),
    "SB 100": ("Bus stops near early voting centers", ["house-1046", "senate-0315"]),
    "SB 794": ("Pregnancy special enrollment coverage dates", ["house-1199", "senate-0474"]),
    "SB 891": ("Perinatal behavioral health", ["house-1673", "senate-0920"]),
    "SB 892": ("Menopause care and coverage", ["house-1086", "senate-0599"]),
    "HB 862": ("Minimum crew size for freight railroads", ["house-0295", "senate-1042", "house-1727", "senate-1393"]),
    "SB 426": ("Public access to divorce records", ["house-1606", "senate-0218", "house-1754", "senate-1392"]),
}
OVERRIDES = {"house-1727", "senate-1393", "house-1754", "senate-1392"}
WATCH = {
    "HB 445": (628, "2026-05-26", "Takes effect January 1, 2027."),
    "SB 100": (107, "2026-04-14", "Takes effect January 1, 2027."),
    "SB 794": (787, "2026-05-26", "Takes effect January 1, 2027."),
    "SB 891": (636, "2026-05-26", "The General Assembly lists effective dates of July 1, 2026 and January 1, 2027."),
    "SB 892": (605, "2026-05-26", "The General Assembly lists effective dates of July 1, 2026, October 1, 2026 and January 1, 2027."),
}
GROUPS = {
    "Voting Yea": "Yea",
    "Voting Nay": "Nay",
    "Not Voting": "Not voting",
    "Excused from Voting": "Excused",
    "Excused (Absent)": "Absent",
}
NAME_ALIASES = {
    "lower": {
        "Speaker": "Joseline Peña-Melnyk",
        "Bagnall": "Heather Bagnall Tudball",
        "White Holland": "Jennifer White Holland",
        "Palakovich Carr": "Julie Palakovich Carr",
        "Johnson, A.": "Andre Johnson",
        "Johnson, S.": "Steve Johnson",
        "Jones, A.": "Adrienne Jones",
        "Jones, D.": "Dana Jones",
        "Long, J.": "Jeff Long",
        "Long, R.": "Bob Long",
        "Morgan, M.": "Matt Morgan",
        "Morgan, T.": "Todd Morgan",
    },
    "upper": {
        "Mr. President": "Bill Ferguson",
        "Lewis Young": "Karen Young",
        "Washington, A.": "Alonzo Washington",
        "Washington, M.": "Mary Washington",
    },
}


def clean(name):
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold()


def bill_url(bill):
    chamber, number = bill.split()
    return f"{SITE}/mgawebsite/Legislation/Details/{chamber.lower()}{int(number):04}?ys=2026RS"


def votes_in_pdf(text):
    groups = {}
    pattern = r"^(" + "|".join(re.escape(group) for group in GROUPS) + r") - (\d+)$"
    headings = list(re.finditer(pattern, text, re.MULTILINE))
    assert len(headings) == len(GROUPS)
    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        rows = text[match.end():end].strip("\n").splitlines()
        names = []
        for row in rows:
            if not row.strip() or "COPY" in row or "Indicates Vote Change" in row:
                continue
            names.extend(name.strip("* ") for name in re.split(r"\s{2,}", row.strip()) if name.strip("* "))
        counts = re.search(r"(\d+) Yeas\s+(\d+) Nays\s+(\d+) Not Voting\s+(\d+) Excused\s+(\d+) Absent", text)
        count = int(match[2])
        assert counts and count == int(counts[i + 1]) and count == len(names), (match[1], count, names)
        groups[GROUPS[match[1]]] = names
    return groups


def build(inputs):
    people = json.loads((ROOT / "state-directory/md.json").read_text())["people"]
    by_last = Counter((person["chamber"], clean(person["name"].split()[-1])) for person in people)
    index = {}
    for person in people:
        chamber, name, identity = person["chamber"], person["name"], person["id"]
        last = clean(name.split()[-1])
        if by_last[chamber, last] == 1:
            index[chamber, last] = identity
        index[chamber, clean(name)] = identity
    for chamber, aliases in NAME_ALIASES.items():
        for label, full_name in aliases.items():
            index[chamber, clean(label)] = index[chamber, clean(full_name)]

    votes = []
    for bill, (topic, sources) in BILLS.items():
        for source in sources:
            house, sequence = source.split("-")
            chamber = {"house": "lower", "senate": "upper"}[house]
            text = (inputs / f"md-{source}.txt").read_text()
            date_text = re.search(r"Legislative Date: (\w+ \d+, \d{4})", text)[1]
            date = datetime.strptime(date_text, "%b %d, %Y").date().isoformat()
            assert re.search(r"\b" + re.escape(bill) + r"\b", text) and int(re.search(r"SEQ NO.\s*(\d+)", text)[1]) == int(sequence)
            choices = {}
            unmatched = []
            grouped = votes_in_pdf(text)
            for choice, names in grouped.items():
                for name in names:
                    identity = index.get((chamber, clean(name)))
                    if identity is None:
                        unmatched.append(name)
                        continue
                    assert identity not in choices, (source, name)
                    choices[identity] = choice
            assert len(choices) + len(unmatched) == (141 if house == "house" else 47)
            if unmatched:
                print(f"{source} unmatched historical labels: {', '.join(unmatched)}")
            action = "Veto override" if source in OVERRIDES else "Floor passage"
            votes.append({
                "id": f"md-{source}", "bill": bill, "title": f"{bill} · {topic} · {action}",
                "date": date, "chamber": chamber, "url": f"{SITE}/2026RS/votes/{house}/{sequence}.pdf",
                "bill_url": bill_url(bill), "choices": choices,
            })
    return {
        "checked_at": CHECKED_AT,
        "bills": [{
            "id": bill, "title": BILLS[bill][0], "action_date": date, "url": bill_url(bill),
            "status": f"Signed into law as Chapter {chapter}. {effective}",
        } for bill, (chapter, date, effective) in WATCH.items()],
        "votes": sorted(votes, key=lambda vote: (vote["date"], vote["id"]), reverse=True),
        "sources": [
            {"label": "Maryland General Assembly bill search and 2027 bill list", "url": SITE + "/mgawebsite/Search/FullText"},
            {"label": "2027 session calendar", "url": SITE + "/Pubs/Other/2027rs-Session-dates.pdf"},
            {"label": "2027 prefiling calendar", "url": SITE + "/pubs-current/2027%20Session%20Prefile%20Bill%20Dates%20of%20Interest.pdf"},
            {"label": "Official 2026 General Assembly roster", "url": SITE + "/Pubs/LegisLegal/2026rs-roster-session.pdf"},
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    args = parser.parse_args()
    records = build(args.inputs)
    output = ROOT / "state-directory/md-records.json"
    output.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(records['bills'])} bills, {len(records['votes'])} roll calls, {sum(len(v['choices']) for v in records['votes'])} matched member votes")
