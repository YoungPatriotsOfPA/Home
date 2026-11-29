#!/usr/bin/env python3
"""Add only certified, positive-vote 2026 Lackawanna GOP write-in winner names.

The county's Write-in Names Report is pinned by SHA-256. A changed edition
requires review before changing the digest or the expected contest counts.
This importer never changes seat statuses or treats an unassigned write-in as
a winner. Dry run is the default.
"""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "committee/lackawanna.json"
SOURCE_URL = "https://www.lackawannacounty.org/Document_center/Department/Elections/WI.6.8.2026.pdf"
SOURCE_SHA = "e77d8df0c8bbda9ddab5856091da026a5864aa89df97343a400a68121eba1ffc"
SOURCE_TITLE = (
    "Lackawanna County certified 2026 Primary Write-in Names Report, June 8, 2026; "
    "128 positive-vote Republican district committee rows explicitly marked WINNER"
)
HEADER = re.compile(
    r"^REP DISTRICT (COMMITTEEMAN|COMMITTEEWOMAN) (.+?)\s+"
    r"Total Write-In Votes\s*:\s*(\d+)\s*$", re.M
)
WINNER = re.compile(r"^\s+([^\n]*?)\s+\*\*WINNER\s+(\d+)\s*$", re.M)


def checked_date(value):
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("--checked-at must be a real YYYY-MM-DD date") from error
    if parsed.isoformat() != value:
        raise argparse.ArgumentTypeError("--checked-at must be YYYY-MM-DD")
    if parsed > datetime.now(ZoneInfo("America/New_York")).date():
        raise argparse.ArgumentTypeError("--checked-at cannot be in the future")
    return value


def parse_winners(pdf):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != SOURCE_SHA:
        raise ValueError(f"certified PDF changed (SHA-256 {digest}); review before changing the pinned digest")
    text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
    if "Lackawanna Primary 2026" not in text or "Write-in Names Report 06/08/2026" not in text:
        raise ValueError("unexpected Lackawanna report title or date")
    headings = list(HEADER.finditer(text))
    if len(headings) != 326:
        raise ValueError(f"expected 326 Republican committee contests, found {len(headings)}")
    winners = {}
    contests = set()
    zero_vote_markers = 0
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        block = text[heading.end():end]
        marked = [(name.strip(), int(votes)) for name, votes in WINNER.findall(block)]
        zero_vote_markers += sum(votes == 0 for _, votes in marked)
        positive = [(name, votes) for name, votes in marked if votes > 0]
        if len(positive) > 1:
            raise ValueError(f"multiple winner names in {heading.group(0)}")
        key = (heading.group(2).strip(),
               "Committeeman" if heading.group(1) == "COMMITTEEMAN" else "Committeewoman")
        if key in contests:
            raise ValueError(f"duplicate contest {key}")
        contests.add(key)
        if positive:
            winners[key] = positive[0][0]
    if len(winners) != 128 or zero_vote_markers != 1:
        raise ValueError(f"unexpected winner markers: {len(winners)} positive, {zero_vote_markers} zero-vote")
    return winners, contests


def reconcile(doc, winners, contests, checked_at):
    if doc["county"] != "Lackawanna" or doc["as_of"] != "2026-06-08":
        raise ValueError("county or certified result date changed")
    if doc["totals"] != {"precincts": 163, "seats": 326, "filled": 193,
                          "empty": 33, "empty_no_filer": 0, "unknown": 100}:
        raise ValueError("county seat inventory or statuses changed; review before importing names")
    if checked_at < doc["checked_at"]:
        raise ValueError("--checked-at cannot predate the county's previous source check")
    sources = [source for source in doc["sources"] if source["url"] == SOURCE_URL]
    if len(sources) != 1 or sources[0]["type"] != "results" or sources[0]["as_of"] != "2026-06-08":
        raise ValueError("certified report source metadata is missing or ambiguous")
    if sources[0].get("sha256", SOURCE_SHA) != SOURCE_SHA:
        raise ValueError("stored report hash differs from pinned edition")
    sources[0]["sha256"] = SOURCE_SHA
    sources[0]["title"] = SOURCE_TITLE
    seats = {}
    for precinct in doc["precincts"]:
        for seat in precinct["seats"]:
            key = (precinct["name"], seat["seat"])
            if key in seats:
                raise ValueError(f"duplicate seat {key}")
            seats[key] = seat
    if len(seats) != 326 or contests != set(seats):
        raise ValueError("certified committee contests do not map one-to-one to the county seats")
    added = refreshed = 0
    for key, name in winners.items():
        seat = seats[key]
        if seat["status"] != "filled" or seat.get("holder", name) != name:
            raise ValueError(f"winner/status mismatch at {key}: {name}")
        if seat.get("source_url", SOURCE_URL) != SOURCE_URL:
            raise ValueError(f"different named-seat source at {key}")
        if "holder" not in seat:
            added += 1
        elif seat.get("source_checked_at") != checked_at:
            refreshed += 1
        seat.update(holder=name, source_url=SOURCE_URL, source_checked_at=checked_at)
    for key, seat in seats.items():
        if key not in winners and seat["status"] == "filled" and "holder" not in seat:
            raise ValueError(f"filled seat has no certified winner name at {key}")
    old_note = (
        "the county's separate June 8 write-in names report explicitly marks 128 "
        "positive-vote Republican district committee winners, counted filled without storing their names."
    )
    if old_note in doc["notes"]:
        doc["notes"] = doc["notes"].replace(
            old_note,
            "the county's separate June 8 write-in names report explicitly marks 128 "
            "positive-vote Republican district committee winners; their names are stored "
            "on the corresponding filled seats with report links."
        )
    doc["checked_at"] = checked_at
    return added, refreshed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True, type=Path, help="saved county Write-in Names Report PDF")
    parser.add_argument("--checked-at", required=True, type=checked_date, help="date the PDF was inspected")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="write verified names into Lackawanna JSON")
    mode.add_argument("--dry-run", action="store_true", help="verify without writing (default)")
    args = parser.parse_args()
    winners, contests = parse_winners(args.pdf)
    doc = json.loads(TARGET.read_text())
    added, refreshed = reconcile(doc, winners, contests, args.checked_at)
    print(f"Lackawanna: 326 contests, 128 certified positive-vote write-in winners; "
          f"{added} names to add, {refreshed} source checks to refresh; statuses unchanged")
    if args.write:
        TARGET.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        print(f"wrote {TARGET}")
    else:
        print("dry run; no file written")


if __name__ == "__main__":
    main()
