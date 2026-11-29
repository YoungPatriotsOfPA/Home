#!/usr/bin/env python3
"""Check the Concord Township roster evidence used by Delaware County.

Save the visible text of https://www.concordrepublicans.com/our-team and pass
that file here. A change in the party roster requires human review before the
county seat statuses are updated.
"""

import argparse
import json
import re
from pathlib import Path


SOURCE = "https://www.concordrepublicans.com/our-team"
EXPECTED = {
    3: ("Raymond Falzone Jr", "Dana Rankin"),
    9: ("Maryann Davis", "Thomas Ferro"),
    10: ("Margaret Brown", "James Hunt Jr."),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster_text", type=Path, help="saved visible page text")
    args = parser.parse_args()
    page = args.roster_text.read_text()
    section = page.split("MEMBERS BY PRECINCT", 1)[1].split("Which precinct do I live in?", 1)[0]
    for precinct, names in EXPECTED.items():
        match = re.search(rf"CONCORD\s+{precinct}\b(.*?)(?=CONCORD\s+\d+\b|\Z)", section, re.I | re.S)
        if not match or any(not re.search(re.escape(name), match.group(1), re.I) for name in names):
            raise SystemExit(f"Concord {precinct}: roster differs from verified names; review the source")

    county = json.loads((Path(__file__).parents[2] / "committee" / "delaware.json").read_text())
    expected_seats = {
        3: {"Committeeman": "Raymond Falzone Jr"},
        9: {"Committeewoman": "Maryann Davis"},
        10: {"Committeeman": None, "Committeewoman": None},
    }
    for precinct, roles in expected_seats.items():
        row = next(p for p in county["precincts"] if p["name"] == f"Concord Township Precinct {precinct}")
        for role, holder in roles.items():
            seat = next(s for s in row["seats"] if s["seat"] == role)
            if seat["status"] != "filled" or seat.get("holder") != holder or seat.get("source_url") != SOURCE:
                raise SystemExit(f"Concord {precinct} {role}: county data differs from reviewed evidence")
    print("Concord roster and four Delaware County seat statuses match reviewed evidence")


if __name__ == "__main__":
    main()
