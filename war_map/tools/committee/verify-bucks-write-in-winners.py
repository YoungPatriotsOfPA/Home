#!/usr/bin/env python3
"""Verify Bucks GOP committee write-in winners against the county's 2026 PDF.

Download the qualified write-in candidate list from the source URL in
war_map/committee/bucks.json, then run this script with its local PDF path.
The SHA guard requires review before accepting a newly published source file.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
RECORD = ROOT / "war_map/committee/bucks.json"
PDF_SHA256 = "b7a200e00feb85b7acaf3822b3f24b85ef1189d7b5516c06504a4c01a3ae3b1d"
SOURCE_URL = "https://www.buckscounty.gov/DocumentCenter/View/27433/2026-General-Primary---Qualified-Write-In-Candidate-Listing?bidId="
WINNERS = {
    ("HILLTOWN TOWNSHIP BLOOMING GLEN 1", "Committeeman"): ("Phillip Roth", 78),
    ("LOWER MAKEFIELD TOWNSHIP NORTH 1", "Committeeman"): ("Allen DePuy", 23),
    ("LOWER SOUTHAMPTON TOWNSHIP WEST 6", "Committeeman"): ("Paul Dukes", 28),
    ("MIDDLETOWN TOWNSHIP UPPER 5", "Committeeman"): ("Michael Whalen", 33),
    ("NEW BRITAIN TOWNSHIP SOUTH 1", "Committeeman"): ("Raymond J. Bleiler, Jr.", 29),
    ("RICHLANDTOWN BOROUGH", "Committeewoman"): ("Iolanda Logan", 22),
    ("SELLERSVILLE BOROUGH DISTRICT 3", "Committeeman"): ("Alan Stendal", 25),
    ("TINICUM TOWNSHIP DELAWARE", "Committeewoman"): ("Irina Ushakov", 29),
}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {Path(sys.argv[0]).name} COUNTY_PDF")
    pdf = Path(sys.argv[1])
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert digest == PDF_SHA256, f"PDF changed: {digest}"
    text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"]).decode()
    assert "2026 General Primary - Qualified Write-In Candidates" in text
    record = json.loads(RECORD.read_text())
    assert record["checked_at"] == "2026-11-28"
    assert any(
        source["url"] == SOURCE_URL
        and source["as_of"] == "2026-05-19"
        and source["sha256"] == PDF_SHA256
        for source in record["sources"]
    )
    precincts = {item["name"]: item for item in record["precincts"]}
    assert len(precincts) == 304
    for (precinct, seat_name), (winner, votes) in WINNERS.items():
        normalized_precinct = re.sub(r"[^A-Z0-9]+", " ", precinct).strip()
        line = next(
            (line for line in text.splitlines()
             if "Republican " + seat_name in line and winner in line
             and normalized_precinct in re.sub(r"[^A-Z0-9]+", " ", line.upper())),
            None,
        )
        assert line is not None, (precinct, seat_name, winner)
        assert str(votes) == line.split()[-1], (precinct, seat_name, votes)
        seats = [seat for seat in precincts[precinct]["seats"] if seat["seat"] == seat_name]
        assert len(seats) == 1
        assert seats[0]["status"] == "filled" and seats[0]["holder"] == winner
        assert seats[0]["source_url"] == SOURCE_URL
        assert seats[0]["source_checked_at"] == "2026-11-28"
    counts = {status: 0 for status in ("filled", "empty", "empty_no_filer", "unknown")}
    for precinct in precincts.values():
        for seat in precinct["seats"]:
            counts[seat["status"]] += 1
    assert counts == {key: record["totals"][key] for key in counts}
    assert record["totals"]["seats"] == sum(counts.values()) == 608
    print("Verified eight Bucks Republican committee write-in winners and county totals")


if __name__ == "__main__":
    main()
