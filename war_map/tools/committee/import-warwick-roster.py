#!/usr/bin/env python3
"""Reconcile Warwick Area GOP's public roster with Lancaster committee seats.

Save https://www.warwick-republicans.com/about as HTML, then run this script
with the saved path. It changes only positively named seats. The page has no
publication date, so a VACANT label is not proof of an election or current
vacancy. Review the dry run before adding --write.
"""

import argparse
import hashlib
import json
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
COUNTY = ROOT / "committee/lancaster.json"
URL = "https://www.warwick-republicans.com/about"
EXPECTED = {
    "Elizabeth Twp": "ELIZABETH TWP",
    "Lititz Boro-1st Ward-1st Precinct": "LITITZ BOROUGH 1-1",
    "Lititz Boro-1st Ward-2nd Precinct": "LITITZ BOROUGH 1-2",
    "Lititz Boro-2nd Ward-1st Precinct": "LITITZ BOROUGH 2-1",
    "Lititz Boro-2nd Ward-2nd Precinct": "LITITZ BOROUGH 2-2",
    "Lititz Boro-3rd Ward-1st Precinct": "LITITZ BOROUGH 3-1",
    "Lititz Boro-3rd Ward-2nd Precinct": "LITITZ BOROUGH 3-2",
    "Warwick Twp-Brunnerville District": "WARWICK TWP - Brunnerville District",
    "Warwick Twp-Clay Newport District": "WARWICK TWP - Clay Newport District",
    "Warwick Twp-Hilltop Manor District": "WARWICK TWP - Hilltop Manor District",
    "Warwick Twp-Kissel Hill District": "WARWICK TWP - Kissel Hill District",
    "Warwick Twp-Millport District": "WARWICK TWP - Millport District",
    "Warwick Twp-Newport West District": "WARWICK TWP - Newport West District",
    "Warwick Twp-Rothsville District": "WARWICK TWP - Rothsville District",
    "Warwick Twp-Southwest District": "WARWICK TWP - Southwest District",
    "Warwick Twp-Woodcrest District": "WARWICK TWP - Woodcrest District",
}


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def roster(raw):
    parser = Text()
    parser.feed(raw.decode("utf-8"))
    parts = parser.parts
    found = {}
    for i, part in enumerate(parts):
        if part != "Committee People:":
            continue
        precinct = parts[i - 1]
        if precinct not in EXPECTED or precinct in found:
            raise ValueError(f"unexpected or repeated precinct: {precinct}")
        j = parts.index("Polling Place:", i + 1) if "Polling Place:" in parts[i + 1:i + 8] else -1
        if j < 0:
            j = parts.index("POLLING PLACE:", i + 1) if "POLLING PLACE:" in parts[i + 1:i + 8] else -1
        if j < 0:
            raise ValueError(f"no polling-place separator: {precinct}")
        names = [x for x in parts[i + 1:j] if not x.startswith("- Committee")]
        if len(names) != 2:
            raise ValueError(f"expected woman and man for {precinct}: {names}")
        found[precinct] = names
    if set(found) != set(EXPECTED):
        raise ValueError(f"roster precinct mismatch: missing {set(EXPECTED) - set(found)}")
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("html", type=Path)
    ap.add_argument("--checked-at", required=True, help="date the live page was checked (YYYY-MM-DD)")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    try:
        valid_date = date.fromisoformat(args.checked_at).isoformat() == args.checked_at
    except ValueError:
        valid_date = False
    if not valid_date:
        ap.error("--checked-at must be YYYY-MM-DD")
    raw = args.html.read_bytes()
    names = roster(raw)
    doc = json.loads(COUNTY.read_text())
    precincts = {p["name"]: p for p in doc["precincts"]}
    changes, conflicts = [], []
    for label, (woman, man) in names.items():
        precinct = precincts[EXPECTED[label]]
        for seat_name, holder in (("Committeewoman", woman), ("Committeeman", man)):
            seat = next(s for s in precinct["seats"] if s["seat"] == seat_name)
            if holder == "VACANT":
                continue
            if seat["status"] == "filled":
                old = seat.get("holder")
                if old and re.sub(r"\W", "", old).lower() != re.sub(r"\W", "", holder).lower():
                    conflicts.append((label, seat_name, old, holder))
                continue
            changes.append((label, seat_name, seat["status"], holder))
            if args.write:
                seat["status"] = "filled"
                seat["holder"] = holder
                seat["source_url"] = URL
                seat["source_checked_at"] = args.checked_at
    print(f"16 precincts; {len(changes)} positive seat updates; {len(conflicts)} name differences")
    for row in changes:
        print("UPDATE", " | ".join(row))
    for row in conflicts:
        print("REVIEW", " | ".join(row))
    if args.write:
        if not changes:
            return
        doc["checked_at"] = args.checked_at
        doc["sources"].append({
            "url": URL,
            "title": f"Warwick Area Republican Committee public member roster (undated; checked {args.checked_at})",
            "type": "roster",
            "as_of": args.checked_at,
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
        doc["notes"] += (" Warwick Area Republican Committee's public roster was checked "
            f"{args.checked_at}; its named members add evidence for filled seats in 16 "
            "Lancaster precincts. Its page is undated and 'VACANT' labels are not "
            "treated as verified vacancies. Different names on seats already filled "
            "by election results are retained for review; this roster may reflect "
            "later appointments or changes.")
        totals = doc["totals"]
        for _, _, previous, _ in changes:
            totals[previous] -= 1
            totals["filled"] += 1
        COUNTY.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        print("Wrote", COUNTY)


if __name__ == "__main__":
    main()
