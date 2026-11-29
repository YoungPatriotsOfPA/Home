#!/usr/bin/env python3
"""Verify Easton's four named voting members against pinned party sources.

Usage: python3 war_map/tools/verify-easton-ct-officers.py --roster /path/to/about.html --rules /path/to/bylaws.pdf
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "states/ct/committee/greater-bridgeport-planning-region.json"
ROSTER_URL = "https://www.eastonrtc.org/about"
ROSTER_SHA = "80796e8e779218623496718d0ffc3c4a96d7977324550db4bde8c781fec1a251"
RULES_SHA = "ae810877fab0064ab2c497b6ce264f5496b6e52bb8f2191946b4554050ca0341"
OFFICERS = ["Darrell Harris", "Jim Waterbury", "John Allan", "Lisa Tasi"]


def check_hash(path: Path, expected: str, parser: argparse.ArgumentParser) -> bytes:
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        parser.error(f"{path} SHA-256 mismatch: {actual}; expected {expected}")
    return raw


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", type=Path, required=True, help="saved Easton About page")
    parser.add_argument("--rules", type=Path, required=True, help="saved Easton bylaws PDF")
    args = parser.parse_args()
    raw = check_hash(args.roster, ROSTER_SHA, parser)
    check_hash(args.rules, RULES_SHA, parser)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw.decode("utf-8")))
    text = re.sub(r"\s+", " ", text)
    if "ERTC Executive Board" not in text:
        parser.error("saved About page lacks executive board section")
    for name in OFFICERS:
        if name not in text:
            parser.error(f"saved About page lacks {name}")

    doc = json.loads(DATA.read_text())
    rows = [p for p in doc["precincts"] if p["name"] == "Easton Republican Town Committee full members"]
    if len(rows) != 1 or len(rows[0]["seats"]) != 30:
        parser.error("Easton needs exactly 30 voting-member seats")
    seats = rows[0]["seats"]
    if [s.get("holder") for s in seats[:4]] != OFFICERS:
        parser.error("Easton named officers differ from source")
    for seat in seats[:4]:
        if (seat.get("status"), seat.get("source_url"), seat.get("source_checked_at")) != ("filled", ROSTER_URL, "2026-11-28"):
            parser.error("named officer lacks filled status or provenance")
    if any(s.get("status") != "unknown" or "holder" in s for s in seats[4:]):
        parser.error("other Easton seats must remain unverified")
    if doc["totals"]["filled"] != 4 or doc["totals"]["unknown"] != 26:
        parser.error("Easton totals mismatch")
    print("Easton RTC: 4 named officers verified as voting members; 26 seats remain unknown")


if __name__ == "__main__":
    main()
