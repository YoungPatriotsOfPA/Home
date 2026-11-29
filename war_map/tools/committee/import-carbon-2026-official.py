#!/usr/bin/env python3
"""Import filed ballot winners from Carbon County's 2026 official result.

The checked JSON snapshot records each contest, allocation, candidate total,
and largest individual write-in. Rebuild that snapshot from the next official
county report before using this script after a later election.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "committee" / "carbon.json"
SNAPSHOT = Path(__file__).with_name("carbon-2026-official-ballot-winners.json")

ALIASES = {
    "East Penn Township": "East Penn Township At Large",
    "Franklin Township": "Franklin Township At Large",
    "Jim Thorpe Borough": "Jim Thorpe Borough At Large",
    "Kidder Township-North": "Kidder Township North",
    "Kidder Township-South": "Kidder Township South",
    "Lansford Borough": "Lansford Borough At Large",
    "Lehighton Borough": "Lehighton Borough At Large",
    "Lower Towamensing Township": "Lower Towamensing Township At Large",
    "Mahoning Township": "Mahoning Township At Large Township",
    "Nesquehoning Borough": "Nesquehoning Borough At Large",
    "Palmerton Borough": "Palmerton Borough At Large",
    "Penn Forest Township": "Penn Forest Township At Large",
    "Summit Hill Borough": "Summit Hill Borough At Large",
    "Towamensing Township": "Towamensing Township At Large",
    "Weatherly Borough": "Weatherly Borough At Large",
    "Weissport Boroguh": "Weissport Borough",  # typo in official report
}


def main():
    data = json.loads(DATA.read_text())
    snap = json.loads(SNAPSHOT.read_text())
    precincts = {p["name"]: p for p in data["precincts"]}
    assert len(snap["contests"]) == len(precincts) == 24
    changed = 0
    for contest in snap["contests"]:
        name = ALIASES.get(contest["source_title"], contest["source_title"])
        precinct = precincts[name]
        capacity = contest["capacity"]
        assert len(precinct["seats"]) == capacity, name
        ranked = sorted(
            contest["ballot_candidates"], key=lambda c: c["votes"], reverse=True
        )
        winners = ranked[:capacity]
        assert [c["name"] for c in winners] == contest["winners"], name
        if winners:
            assert min(c["votes"] for c in winners) > contest[
                "max_individual_write_in_votes"
            ], name
        if len(ranked) > capacity:
            assert ranked[capacity - 1]["votes"] > ranked[capacity]["votes"], name
        for index, winner in enumerate(winners):
            seat = precinct["seats"][index]
            if seat["status"] == "filled":
                assert seat.get("holder") == winner["name"], name
                seat["source_url"] = snap["source_url"]
                seat["source_checked_at"] = snap["checked_at"]
                continue
            assert seat["status"] == "unknown", (name, seat)
            seat["status"] = "filled"
            seat["holder"] = winner["name"]
            seat["source_url"] = snap["source_url"]
            seat["source_checked_at"] = snap["checked_at"]
            data["totals"]["unknown"] -= 1
            data["totals"]["filled"] += 1
            changed += 1

    data["checked_at"] = snap["checked_at"]
    # Keep as_of at the election/certification date: current appointments or
    # resignations are not established by the results report.
    data["as_of"] = snap["source_date"]
    data["notes"] = (
        "Carbon County's 61-page 2026 OFFICIAL RESULTS PDF enumerates Republican "
        "committee contests for all 24 municipal units. Their printed Vote for "
        "capacities sum to 99 seats. Several constituencies span multiple polling "
        "precincts and cannot be assigned to one map polygon. The report was "
        "retrieved through a public web archive and checked November 28, 2026; "
        "the direct county PDF URL returned HTTP 404. It identifies 57 filed Republican "
        "ballot candidates who won within the printed municipal allocations; "
        "their names are counted filled as of the June 2 election certification. "
        "The remaining 42 seats are unknown: write-in acceptance, later party "
        "appointments, and current vacancies are not established. The report "
        "places contest headings after result tables and splits Penn Forest "
        "across a page break; the checked snapshot records those alignments. "
        "The undated party directory contains stale or conflicting entries and "
        "was not used for seat status."
    )
    DATA.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"Carbon: {changed} filed winners imported; totals {data['totals']}")


if __name__ == "__main__":
    main()
