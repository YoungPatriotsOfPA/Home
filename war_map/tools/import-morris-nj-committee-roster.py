#!/usr/bin/env python3
"""Verify or import names from the pinned October 8, 2026 Morris GOP roster.

The clerk PDF contains voter IDs and residential addresses. This importer reads them
only to locate rows; it stores names, source URL, and check date, never IDs or addresses.
It does not change seat statuses or infer that an unlisted slot is vacant.

Requires Poppler's pdftotext. See war_map/states/README.md for usage.
"""

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "states/nj/committee/morris-county.json"
SOURCE_URL = (
    "https://www.morriscountyclerk.org/files/sharedassets/clerk/v/31/elections/"
    "past-results/republican-county-committee-100826.pdf"
)
SHA256 = "160c17b36e4ce158d91bcdf4ceddd41f3bcffc10fc1a9247e0c4eb9d56792823"
AS_OF = "2026-10-08"
NS = {"x": "http://www.w3.org/1999/xhtml"}
VOTER_ID = re.compile(r"[A-Z]\d{10}")


def pdf_text(pdf: Path, *options: str) -> str:
    return subprocess.check_output(
        ["pdftotext", *options, str(pdf), "-"], text=True
    )


def words_in(line: ET.Element) -> list[ET.Element]:
    return line.findall("x:word", NS)


def x(word: ET.Element) -> float:
    return float(word.attrib["xMin"])


def y(word: ET.Element) -> float:
    return float(word.attrib["yMin"])


def normalize_name(parts: list[str]) -> str:
    comma = next((i for i, part in enumerate(parts) if "," in part), None)
    if comma is None:
        raise ValueError(f"Name row has no surname comma: {parts!r}")
    surname = " ".join(parts[: comma + 1]).rstrip(",")
    given = " ".join(parts[comma + 1 :])
    name = " ".join((given + " " + surname).split()).title().replace("- ", "-")
    return re.sub(r"\bMc([a-z])", lambda match: "Mc" + match[1].upper(), name)


def extract_roster(pdf: Path, expected_districts: set[str]) -> dict[str, list[str]]:
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA256:
        raise ValueError("PDF SHA-256 differs from the reviewed October 8 clerk roster")
    cover = pdf_text(pdf, "-f", "1", "-l", "1", "-layout")
    if not all(part in cover for part in ("10/08/2026", "County Committee", "Morris County", "Page 1 of 124", "Party:", "Republican")):
        raise ValueError("Unexpected Morris roster cover")
    raw = pdf_text(pdf, "-raw")
    if len(VOTER_ID.findall(raw)) != 564 or len(re.findall(r"\bREP CC\b", raw)) != 564:
        raise ValueError("PDF no longer has exactly 564 Republican county committee rows")

    root = ET.fromstring(pdf_text(pdf, "-bbox-layout"))
    pages = root.findall(".//x:page", NS)
    if len(pages) != 124:
        raise ValueError(f"Expected 124 PDF pages, found {len(pages)}")
    roster: dict[str, list[str]] = {}
    for page in pages[2:]:
        lines = []
        for line in page.findall(".//x:line", NS):
            words = words_in(line)
            lines.append(
                (float(line.attrib["yMin"]), " ".join(word.text or "" for word in words), words)
            )
        headings = sorted(
            (line for line in lines if line[1] in expected_districts), key=lambda line: line[0]
        )
        for index, (start, district, _) in enumerate(headings):
            if district in roster:
                raise ValueError(f"Repeated district heading: {district}")
            end = headings[index + 1][0] if index + 1 < len(headings) else 792.0
            section = [line for line in lines if start <= line[0] < end]
            header = [word for line_y, _, words in section if line_y < start + 40 for word in words]
            name_headers = [word for word in header if word.text == "Name"]
            status_headers = [word for word in header if word.text == "Status"]
            if len(name_headers) != 1 or len(status_headers) != 1:
                raise ValueError(f"Missing or ambiguous table columns: {district}")
            name_x, status_x = x(name_headers[0]), x(status_headers[0])
            ids = sorted(
                (line_y, text)
                for line_y, text, _ in section
                if VOTER_ID.fullmatch(text)
            )
            name_words = sorted(
                (
                    (y(word), x(word), word.text or "")
                    for line_y, _, words in section
                    if line_y > start + 30
                    for word in words
                    if name_x - 1 <= x(word) < status_x - 1
                ),
                key=lambda item: (item[0], item[1]),
            )
            commas = [(i, word) for i, word in enumerate(name_words) if "," in word[2]]
            if len(commas) != len(ids):
                raise ValueError(f"Voter ID/name count mismatch in {district}")

            def surname_start(row_index: int) -> int:
                comma_index, comma_word = commas[row_index]
                id_y = ids[row_index][0]
                first = comma_index
                while (
                    first > 0
                    and name_words[first - 1][0] >= id_y - 10
                    and comma_word[0] - name_words[first - 1][0] <= 10.5
                    and "," not in name_words[first - 1][2]
                ):
                    first -= 1
                return first

            members = []
            for row_index in range(len(ids)):
                first = surname_start(row_index)
                last = surname_start(row_index + 1) if row_index + 1 < len(ids) else len(name_words)
                if first >= last:
                    raise ValueError(f"Overlapping name rows in {district}")
                members.append(normalize_name([word[2] for word in name_words[first:last]]))
            roster[district] = members

    missing = expected_districts - roster.keys()
    extra = roster.keys() - expected_districts
    if len(roster) != 396 or missing or extra:
        raise ValueError(f"District headings changed: {len(roster)=}, {missing=}, {extra=}")
    if sum(map(len, roster.values())) != 564:
        raise ValueError("Parsed name total differs from the official 564 member total")
    return roster


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="Downloaded October 8, 2026 Morris clerk PDF")
    parser.add_argument("--write", action="store_true", help="Write verified names into the county JSON")
    parser.add_argument("--checked-at", type=date.fromisoformat, help="Required with --write (YYYY-MM-DD)")
    args = parser.parse_args()
    if args.write != (args.checked_at is not None):
        parser.error("--write and --checked-at must be supplied together")
    if args.checked_at and not (date.fromisoformat(AS_OF) <= args.checked_at <= date.today()):
        parser.error("--checked-at must be between the roster date and today")

    doc = json.loads(TARGET.read_text())
    precincts = {row["name"]: row for row in doc["precincts"]}
    if len(precincts) != 396 or len(doc["precincts"]) != 396:
        raise ValueError("County JSON no longer has 396 unique districts")
    if not any(source["url"] == SOURCE_URL and source.get("as_of") == AS_OF for source in doc["sources"]):
        raise ValueError("Current source URL/date missing from county JSON")
    roster = extract_roster(args.pdf, set(precincts))
    changed = 0
    for district, row in precincts.items():
        seats = row["seats"]
        if len(seats) != 2:
            raise ValueError(f"Expected two seats in {district}")
        filled = [seat for seat in seats if seat["status"] == "filled"]
        names = roster[district]
        if len(filled) != len(names):
            raise ValueError(f"Roster/filled status mismatch in {district}")
        for seat, name in zip(filled, names):
            if args.write:
                seat.update(holder=name, source_url=SOURCE_URL, source_checked_at=args.checked_at.isoformat())
                changed += 1
            elif seat.get("holder") != name or seat.get("source_url") != SOURCE_URL:
                raise ValueError(f"Current named seat differs from pinned PDF: {district}")
        for seat in seats:
            if seat["status"] != "filled" and "holder" in seat:
                raise ValueError(f"Unverified seat has a holder in {district}")
    if args.write:
        doc["checked_at"] = args.checked_at.isoformat()
        TARGET.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    print(f"Morris roster verified: {len(roster)} districts, {sum(map(len, roster.values()))} named seats" + (f"; wrote {changed}" if args.write else "; no changes"))


if __name__ == "__main__":
    main()
