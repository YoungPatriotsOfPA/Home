#!/usr/bin/env python3
"""Verify Merrimack County GOP's 40 named 2025-2026 committee members.

Save https://www.merrimackcountygop.com/mcrc-members-delegates/ as HTML.
Run with its local path; add --write after reviewing a new county record.
The city's separately apportioned 13 seats remain unverified.
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / "states/nh/committee/merrimack-county.json"
SOURCE = "https://www.merrimackcountygop.com/mcrc-members-delegates/"
SHA256 = "4abb44c54061c39fd5733c77d8e6c9e496624049fc1d24c902d0ba54a27b3727"
CHECKED = "2026-11-28"


def roster_names(raw):
    page = raw.decode("utf-8")
    if "2025-2026 MCRC Members" not in page or "2025-2026 Delegates" not in page:
        raise ValueError("Merrimack membership heading changed")
    match = re.search(r"<p>Louise Andrus, Salisbury(.*?)Ruth Ann Zaccaria, Danbury</p>",
                      page, re.S)
    if not match:
        raise ValueError("Merrimack member list changed")
    items = re.split(r"<br\s*/?>", "Louise Andrus, Salisbury" + match.group(1)
                     + "Ruth Ann Zaccaria, Danbury")
    names = [html.unescape(item.split(", ", 1)[0]).strip() for item in items]
    if len(names) != 40 or len(set(names)) != 40:
        raise ValueError("Merrimack county member count changed")
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_file", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = args.html_file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Merrimack source hash changed; review before updating")
    names = roster_names(raw)
    doc = json.loads(COUNTY.read_text())
    county, city = doc["precincts"]
    if doc["county"] != "Merrimack County" or doc["coverage"] != "partial" or \
            county["name"] != "Merrimack County Committee" or \
            city["name"] != "Concord City Committee" or \
            len(county["seats"]) != 40 or len(city["seats"]) != 13 or \
            any(s["status"] != "filled" for s in county["seats"]) or \
            any(s["status"] != "unknown" for s in city["seats"]):
        raise ValueError("Merrimack apportioned seat inventory changed")
    source = next(s for s in doc["sources"] if s["url"] == SOURCE)
    if args.write:
        if any(s.get("holder") for s in county["seats"]):
            raise ValueError("Existing named seats require manual reconciliation")
        source["sha256"] = SHA256
        for seat, name in zip(county["seats"], names):
            seat.update(holder=name, source_url=SOURCE, source_checked_at=CHECKED)
        doc["notes"] += (" The 40 Merrimack County names are stored in the order"
                         " published on the county's 2025-2026 member list. Numbered"
                         " slots are inventory labels, not a rank or a distinct office."
                         " The separate Concord City Committee's 13 occupants remain unknown.")
        COUNTY.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    if source.get("sha256") != SHA256 or any(
        seat != {"seat": f"Apportioned member {i}", "status": "filled",
                 "holder": name, "source_url": SOURCE, "source_checked_at": CHECKED}
        for i, (seat, name) in enumerate(zip(county["seats"], names), 1)
    ):
        raise ValueError("Stored Merrimack names or provenance differ")
    print("Merrimack, NH: 40 named county members verified; Concord City 13 unknown")


if __name__ == "__main__":
    main()
