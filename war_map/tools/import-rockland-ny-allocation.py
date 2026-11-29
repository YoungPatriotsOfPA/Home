#!/usr/bin/env python3
"""Rebuild Rockland's GOP committee district inventory from the 2026 BOE table.

The checked CSV is a transcription of the county's "Committee Petitions 2026"
PDF. District rows sum to 1,067 seats, while the PDF prints a 1,050-seat
county subtotal. Keep coverage partial until the BOE reconciles that conflict.
This importer preserves result-verified winners already in the county file.

Usage: python3 -I war_map/tools/import-rockland-ny-allocation.py [--check]
"""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "states/ny/committee/rockland-2026-republican-allocation.csv"
DEST = ROOT / "states/ny/committee/rockland-county.json"
SOURCE = "https://www.rocklandcountyny.gov/home/showpublisheddocument/50/639071885668370000"
CHECKED = "2026-11-28"


def build():
    data = json.loads(DEST.read_text())
    old = {row["name"]: row for row in data["precincts"]}
    seen = set()
    precincts = []
    with CSV.open(newline="") as handle:
        for row in csv.DictReader(handle):
            town = row["town"]
            ward = int(row["ward"])
            district = int(row["district"])
            count = int(row["seats"])
            if count < 0 or count > 4:
                raise ValueError(f"invalid seat count: {row}")
            key = (town, ward, district)
            if key in seen:
                raise ValueError(f"duplicate district: {key}")
            seen.add(key)
            name = f"{town} ED {district}"
            prior = old.get(name, {}).get("seats", [])
            if len(prior) > count:
                raise ValueError(f"verified seats exceed allocation: {name}")
            seats = [dict(s) for s in prior]
            seats.extend({"seat": f"Member {i}", "status": "unknown"}
                         for i in range(len(seats) + 1, count + 1))
            precincts.append({"name": name, "seats": seats})
    missing = set(old) - {row["name"] for row in precincts}
    if missing:
        raise ValueError(f"prior result district absent from allocation: {sorted(missing)}")
    if len(precincts) != 308 or sum(len(p["seats"]) for p in precincts) != 1067:
        raise ValueError("transcription differs from checked 308 rows / 1,067 row-sum seats")
    data["precincts"] = precincts
    data["method"] = "seat_allocation"
    data["checked_at"] = CHECKED
    data["as_of"] = CHECKED
    data["coverage"] = "partial"
    data["coverage_note"] = (
        "The BOE 2026 table lists 308 Republican district rows: 210 with four "
        "seats, 33 with three, 64 with two, and one with zero. Their sum is "
        "1,067, but the PDF prints a 1,050-seat county subtotal. Allocation "
        "needs BOE reconciliation before county coverage can be certified full."
    )
    if SOURCE not in {s["url"] for s in data["sources"]}:
        data["sources"].append({
            "url": SOURCE,
            "title": "Rockland County BOE Committee Petitions 2026, Republican district seat-allocation table",
            "type": "rules",
            "as_of": CHECKED,
        })
    data["notes"] = (
        "The official 2026 BOE committee-petitions table supplies district-level "
        "Republican seat allocations, including a zero-seat Orangetown ED 31. "
        "The 308 rows add to 1,067 seats (210×4 + 33×3 + 64×2), 17 more than "
        "its printed 1,050-seat county subtotal; this unresolved source discrepancy keeps coverage "
        "partial. Existing portal-designated winners in eight contested "
        "districts are preserved. All other occupancy stays unknown; the "
        "allocation table is not a membership roster."
    )
    statuses = ("filled", "empty", "empty_no_filer", "unknown")
    counts = {status: sum(s["status"] == status
                          for p in precincts for s in p["seats"])
              for status in statuses}
    data["totals"] = {"precincts": len(precincts),
                      "seats": sum(counts.values()), **counts}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def main():
    rendered = build()
    if "--check" in sys.argv:
        if DEST.read_text() != rendered:
            raise SystemExit("Rockland allocation output is stale; rerun without --check")
        print("Rockland allocation is current")
    else:
        DEST.write_text(rendered)
        print("Updated Rockland allocation: 308 districts, 1,067 row-sum seats; coverage partial")


if __name__ == "__main__":
    main()
