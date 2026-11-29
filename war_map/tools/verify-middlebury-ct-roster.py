#!/usr/bin/env python3
"""Verify the positive Middlebury RTC inventory against a saved party page.

Usage: python3 war_map/tools/verify-middlebury-ct-roster.py --html /path/to/about.html
The HTML must be saved from https://www.middleburyrtc.com/about on 2026-11-28.
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "states/ct/committee/naugatuck-valley-planning-region.json"
URL = "https://www.middleburyrtc.com/about"
SHA256 = "2ae38cfc3a057fd41026aacf2604f014b529af3a666f8681020f40e1de4b9624"
MEMBERS = [
    "John Calabrese", "Chip Kuehnle", "Christopher Gilbertie", "Nat Kuppuraj",
    "Paul Anderson", "Joseph Bernardi", "Paul Bialobrzeski", "Paul Bowler",
    "Brendan Browne", "Vin Cipriano", "John Jenusaitis", "Tom King",
    "Dana Moreira", "Brian Shaban", "Rita Smith", "Robert Smith",
    "Terry Smith", "Ed St. John", "Elaine Strobel", "George Tzepos",
    "Harold Zinno",
]
ALTERNATES = ["Jonathan Calabrese", "Thomas Holmes", "Brett Kales", "Dean Koulouris"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path, help="saved public About page")
    args = parser.parse_args()
    raw = args.html.read_bytes()
    actual_hash = hashlib.sha256(raw).hexdigest()
    if actual_hash != SHA256:
        parser.error(f"source SHA-256 mismatch: {actual_hash}; expected {SHA256}")
    source = html.unescape(re.sub(r"<[^>]+>", " ", raw.decode("utf-8")))
    source = re.sub(r"\s+", " ", source)
    for name in MEMBERS + ALTERNATES:
        if name not in source:
            parser.error(f"source is missing {name}")
    if "Town Committee Members" not in source or "Alternates:" not in source:
        parser.error("source does not separate members from alternates")

    data = json.loads(DATA.read_text())
    rows = [p for p in data["precincts"] if p["name"] == "Middlebury Republican Town Committee listed members"]
    if len(rows) != 1:
        parser.error("expected exactly one Middlebury town committee record")
    seats = rows[0]["seats"]
    holders = [s.get("holder") for s in seats]
    if holders != MEMBERS or len(seats) != 21:
        parser.error("Middlebury seats differ from the pinned 21-member roster")
    if any(s.get("status") != "filled" or s.get("source_url") != URL or
           s.get("source_checked_at") != "2026-11-28" for s in seats):
        parser.error("Middlebury status or provenance is incomplete")
    if any(a in holders for a in ALTERNATES):
        parser.error("an alternate was counted as a regular member")
    print("Middlebury RTC: 21 named members verified; 4 alternates excluded; capacity unverified")


if __name__ == "__main__":
    main()
