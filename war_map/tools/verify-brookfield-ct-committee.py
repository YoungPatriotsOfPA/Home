#!/usr/bin/env python3
"""Reconcile Brookfield's 2026 regular caucus slate with its live party roster."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "states/ct/committee/western-connecticut-planning-region.json"
PARTY_URL = "https://www.brookfieldgop.com/"
CAUCUS_URL = "https://patch.com/connecticut/brookfield/brookfield-republicans-elects-25-member-town-committee-slate"
CHECKED = "2026-11-28"

# Each name was selected for a regular seat at the January 8 caucus and still
# appears on the party's live BRTC Members page. That page also lists alternates,
# so names appearing there alone do not establish regular-seat membership.
REGULAR_AND_CURRENT = [
    "Jeffrey Bronn", "Mel Butow", "Sara Coffey", "Harry Shaker",
    "Andy Corea", "Sarah Devine", "Lesley Couig", "Rose DeMarco",
    "Chris Dickinson", "Alan Donnelly", "Michael Einzig",
    "Victoria Guarino", "Bobby Guarino", "Anne Marie Harding",
    "Stephen Harding Sr.", "Karl Hinger", "Leanna Hinger",
    "Elena Lopez", "Elliott C. Morales", "Greg Petriccione",
    "Erin Scalera", "Donna Sedlack", "Joellen Stipak", "Gavin Zaletsky",
]

data = json.loads(PATH.read_text())
unit = next(p for p in data["precincts"] if p["name"] == "Brookfield Republican Town Committee at-large positions")
assert len(unit["seats"]) == 25 and len(REGULAR_AND_CURRENT) == 24
if (
    [s.get("holder") for s in unit["seats"][:24]] == REGULAR_AND_CURRENT
    and all(s["status"] == "filled" for s in unit["seats"][:24])
    and unit["seats"][24]["status"] == "unknown"
    and any(s["url"] == PARTY_URL for s in data["sources"])
):
    print("Brookfield 24 regular members already verified")
    raise SystemExit(0)
assert all(s["status"] == "unknown" for s in unit["seats"])
assert any(s["url"] == CAUCUS_URL for s in data["sources"])
assert not any(s["url"] == PARTY_URL for s in data["sources"])

data["sources"].append({
    "url": PARTY_URL,
    "title": "Brookfield Republican Town Committee live BRTC Members list, checked November 28, 2026; 24 names also match the January 2026 regular-seat caucus list (the page also includes alternates)",
    "type": "roster",
    "as_of": CHECKED,
    "checked_at": CHECKED,
})
for seat, name in zip(unit["seats"], REGULAR_AND_CURRENT):
    seat.update({
        "status": "filled",
        "holder": name,
        "source_url": PARTY_URL,
        "source_checked_at": CHECKED,
        "note": "Named in the January 8 regular-seat caucus report and on the party's live member list; name variants reconciled across sources.",
    })
unit["seats"][24]["note"] = (
    "Ernesto Davila was named among 25 January caucus selections but is absent "
    "from the party's current member list. This position's current status is unknown."
)
data["totals"]["filled"] += 24
data["totals"]["unknown"] -= 24
data["coverage_note"] = data["coverage_note"].replace(
    "a January 8, 2026 caucus selected 25 people, but final March occupancy remains unknown",
    "24 January 2026 regular-seat selections also appear on the party's current member list, while one remains unknown",
)
data["notes"] = data["notes"].replace(
    "A January 9, 2026 report names 25 caucus selections, but a post-caucus certified election or current roster was not located; all 25 positions remain unknown. The 2025 membership list elsewhere on the Brookfield party site is stale and excluded. Later membership changes, if any, are unverified.",
    "A January 9, 2026 direct caucus report names 25 regular-seat selections. The party's live member list checked November 28 includes 24 of those names, allowing a cross-source regular-seat roster; it also includes alternates, who are excluded. Ernesto Davila appears only in the January report, so the remaining seat is unknown. Name variants (Jeff/Jeffrey, Bobby/Robert, Steve/Stephen, Alan Donnely/Donnelly, and Jo Elen Stipak/Joellen Stipak) were reconciled across the two sources. Later membership changes, if any, are unverified.",
)
PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
