#!/usr/bin/env python3
"""Verify two certified 2026 Berks county committee write-in winners.

Usage: python3 -I war_map/tools/committee/import-berks-certified-writeins.py report.pdf
The official report edition is pinned by SHA-256. Review a changed report before
updating the digest or mappings; anonymous write-in totals are never winners.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "committee/berks.json"
REPORT_URL = "https://www.berkspa.gov/getmedia/3b6ee6f8-7498-47d9-bf3c-ab7203d0517e/Summary-Report-5-19-2026.pdf"
REPORT_SHA = "e422cc4332c5391a3d8dbffaf865e4898d1abcab857ca99df05bafe3b8ade08d"
WINNERS = (
    ("REP County Committeeman Albany Twp", "Albany Twp", "Committeeman", "Bradley O. Gammons", 13),
    ("REP County Committeeperson Rockland Twp 2", "Rockland Twp 2", "Committeeperson", "Ericka M. Thomas-Ernst", 10),
)


def main(path: Path) -> None:
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == REPORT_SHA, "Official report changed; inspect the new edition"
    text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
    assert "OFFICIAL RESULTS" in text and "2026 General Primary" in text
    doc = json.loads(TARGET.read_text())
    assert doc["totals"]["seats"] == 548 and doc["totals"]["filled"] == 95
    assert any(s["url"] == REPORT_URL and s.get("sha256") == REPORT_SHA for s in doc["sources"])
    for contest, precinct, seat_name, holder, votes in WINNERS:
        blocks = re.findall(rf"(?m)^\s*{re.escape(contest)}\s*$([\s\S]*?)(?=^\s*REP County |\Z)", text)
        assert len(blocks) == 1, f"Missing or duplicate contest: {contest}"
        block = blocks[0]
        assert re.search(rf"(?m)^\s*Write-In: {re.escape(holder)}\s+{votes}\s+", block), holder
        matching = [p for p in doc["precincts"] if p["name"] == precinct]
        assert len(matching) == 1
        seats = [s for s in matching[0]["seats"] if s["seat"] == seat_name]
        assert len(seats) == 1 and seats[0]["status"] == "filled"
        seats[0].pop("holder", None)
        print(precinct, seat_name, 'verified winner', votes)
    doc["checked_at"] = "2026-11-28"
    doc["notes"] = doc["notes"].replace(
        "Its two named winning write-ins (Albany Twp Committeeman and Rockland Twp 2 Committeeperson) are recorded from the official Grand Totals report; unnamed write-in totals remain unknown.",
        "Its two certified write-in winners (Albany Twp Committeeman and Rockland Twp 2 Committeeperson) are counted filled without storing their names; unresolved write-in totals remain unknown.",
    ).replace(
        "the winning candidate as printed, including the two named certified write-ins.",
        "the winning ballot candidate as printed; certified write-in winners are counted without names.",
    )
    assert "without storing their names" in doc["notes"]
    TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: import-berks-certified-writeins.py report.pdf")
    main(Path(sys.argv[1]))
