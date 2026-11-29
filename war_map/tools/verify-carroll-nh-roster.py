#!/usr/bin/env python3
"""Verify the Carroll County, NH, 2025-2026 voting-member roster.

Save https://carrollcountyrepublicans.org/carroll/about/ as HTML. Run with the
saved path; add --write only after reviewing a new source edition. The 23
numbered slots in the War Map are inventory labels, not ranked offices.
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / "states/nh/committee/carroll-county.json"
SOURCE = "https://carrollcountyrepublicans.org/carroll/about/"
SHA256 = "7ce18d138a92eea2a8f9d9d9e3989d7127083ac5635d5ff435334222017d7c2d"
CHECKED = "2026-11-28"
NAMES = [
    "Kent Baughn", "Wayne Beyer", "Maureen Blanchard", "Craig Bona",
    "Glenn Cordelli", "Jerry Goodrich", "Stacie Goodrich", "Malcolm Hope",
    "John Hartman", "Jennifer LePla", "Julie Licciardi", "Julie Maiorano",
    "Mark McConkey", "Wendy Richardson", "Maryanne Shakir", "Raymond Shakir",
    "Gus Stratton", "Nella Thompson", "Norman Tregenza", "James Umberger",
    "Karen Umberger", "Brett Williams", "Sharon Wilson",
]


def roster_names(source_html):
    match = re.search(
        r"<p><strong>23 Voting Members 2025-2026</strong></p>\s*<p>(.*?)</p>",
        source_html, re.S,
    )
    if not match:
        raise ValueError("Carroll voting-member heading or list changed")
    names = [html.unescape(re.sub(r"<[^>]+>", "", part)).strip()
             for part in re.split(r"<br\s*/?>", match.group(1))]
    return [name for name in names if name]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_file", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = args.html_file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Carroll source hash changed; review it before updating")
    if roster_names(raw.decode("utf-8")) != NAMES or len(set(NAMES)) != 23:
        raise ValueError("Carroll named voting-member roster differs")

    doc = json.loads(COUNTY.read_text())
    seats = doc["precincts"][0]["seats"]
    if doc["county"] != "Carroll County" or doc["coverage"] != "full" or \
            doc["totals"] != {"precincts": 1, "seats": 23, "filled": 23,
                              "empty": 0, "empty_no_filer": 0, "unknown": 0} or \
            [s["seat"] for s in seats] != [f"Apportioned member {i}" for i in range(1, 24)]:
        raise ValueError("Carroll seat inventory changed")
    source = next(s for s in doc["sources"] if s["url"] == SOURCE)
    if args.write:
        if any(s.get("holder") for s in seats):
            raise ValueError("Existing named seats need manual reconciliation")
        source["sha256"] = SHA256
        for seat, name in zip(seats, NAMES):
            seat.update(holder=name, source_url=SOURCE, source_checked_at=CHECKED)
        doc["notes"] += (" The 23 names now appear in the same order as the county's"
                         " 2025-2026 voting-member list; numbered slots are inventory"
                         " labels, not a published rank or distinct office assignment.")
        COUNTY.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    if source.get("sha256") != SHA256 or any(
        seat != {"seat": f"Apportioned member {i}", "status": "filled",
                 "holder": name, "source_url": SOURCE, "source_checked_at": CHECKED}
        for i, (seat, name) in enumerate(zip(seats, NAMES), 1)
    ):
        raise ValueError("Stored Carroll member names or provenance differ")
    print("Carroll, NH: 23 source-listed voting members verified")


if __name__ == "__main__":
    main()
