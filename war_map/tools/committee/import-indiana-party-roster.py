#!/usr/bin/env python3
"""Apply Indiana GOP's public precinct roster to 2026 committee seat data.

The checked snapshot is deliberately explicit. Recheck the live source and
replace the snapshot before rerunning after a later election or party update.
Roster omissions are never used to infer vacancies.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "committee" / "indiana.json"
SNAPSHOT = Path(__file__).with_name("indiana-party-roster-2026-11-28.json")

# These names have no equivalent named 2026 ballot winner in the seat file.
# The roster supplies direct post-election membership evidence. Other roster
# names are already represented by ballot winners, often with nicknames or
# middle initials, and must not be double-counted.
ADDITIONS = {
    "BLAIRSVILLE #3": ["Michael Predko", "Noah Predko"],
    "BUFFINGTON #1": ["Timothy Nelson"],
    "BURRELL #2": ["Cory Schaeffer"],
    "CHERRYHILL #1": ["Cory Sturgeon"],
    "CONEMAUGH #1": ["Jill Mountain"],
    "HOMER CITY #2": ["Bob Williams"],
    "INDIANA #2-1": ["Jason Stiteler"],
    "EAST WHEATFIELD #1": ["Rudolph E. Kabasta, Jr."],
    "WEST WHEATFIELD #1": ["Rachel McGregor"],
    "WHITE #1": ["Patti Streams-Warman"],
    "WHITE #4-5": ["Jesse Daniel"],
}

ALIASES = {
    "BLAIRSVILLE #3": "Blairsville #3",
    "BUFFINGTON #1": "Buffington #1",
    "BURRELL #2": "Burrell #2",
    "CHERRYHILL #1": "Cherryhill #1",
    "CONEMAUGH #1": "Conemaugh #1",
    "HOMER CITY #2": "Homer City #2",
    "INDIANA #2-1": "Indiana #2-1",
    "EAST WHEATFIELD #1": "East Wheatfield #1",
    "WEST WHEATFIELD #1": "West Wheatfield #1",
    "WHITE #1": "White #1",
    "WHITE #4-5": "White #4-5",
}


def main():
    data = json.loads(DATA.read_text())
    snapshot = json.loads(SNAPSHOT.read_text())
    roster = {p["precinct"]: p["members"] for p in snapshot["precincts"]}
    precincts = {p["name"]: p for p in data["precincts"]}
    changed = 0
    for precinct_name, members in ADDITIONS.items():
        assert precinct_name in precincts, precinct_name
        listed = roster[ALIASES[precinct_name]]
        precinct = precincts[precinct_name]
        for member in members:
            assert member in listed, (precinct_name, member)
            existing = next((s for s in precinct["seats"] if s.get("holder") == member), None)
            if existing is not None:
                existing["source_url"] = snapshot["source_url"]
                existing["source_checked_at"] = snapshot["checked_at"]
                continue
            seat = next(
                (s for s in precinct["seats"] if s["status"] in ("unknown", "empty")),
                None,
            )
            assert seat is not None, precinct_name
            old = seat["status"]
            seat["status"] = "filled"
            seat["holder"] = member
            seat["source_url"] = snapshot["source_url"]
            seat["source_checked_at"] = snapshot["checked_at"]
            data["totals"][old] -= 1
            data["totals"]["filled"] += 1
            changed += 1

    source = {
        "url": snapshot["source_url"],
        "title": (
            "Indiana County Republican Committee public precinct member roster "
            "(undated roster on 2026 leadership page; checked 2026-11-28)"
        ),
        "type": "roster",
        "as_of": snapshot["checked_at"],
    }
    if not any(s["url"] == source["url"] for s in data["sources"]):
        data["sources"].append(source)
    note = (
        " The Indiana County GOP leadership page, checked November 28, 2026, "
        "names precinct committee members and identifies the chair elected "
        "after the 2026 primary. Its roster has no separate update date. "
        "Twelve additional named members are counted filled from that public "
        "roster, including one in Conemaugh #1 whose official primary contest "
        "had zero votes and who may have been appointed later. Omitted "
        "precincts or second members are not treated as vacancies."
    )
    if note not in data["notes"]:
        data["notes"] += note
    data["checked_at"] = snapshot["checked_at"]
    # The roster names only these twelve seats. The county's other seats still
    # reflect the June 2026 election results, so retain that county-wide date.
    data["as_of"] = "2026-06-03"
    DATA.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"Indiana: {changed} roster members added; totals {data['totals']}")


if __name__ == "__main__":
    main()
