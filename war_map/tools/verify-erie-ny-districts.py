#!/usr/bin/env python3
"""Verify Erie's 652 committee districts against its 2026 BOE district book.

Download the 2026 Apportionment Book from the Erie County Board of Elections,
then run this script with the PDF path. It validates the existing district list
without changing committee seat statuses. The book says nothing about members,
election winners, or vacancies.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / "states/ny/committee/erie-county.json"
URL = "https://elections.erie.gov/PDFs/2026%20ApportionmentBook%203-3-26.pdf"
SHA256 = "d5395f30fd59339a44fc299479c88c2970db6b080108874ee921d46ad8273855"


def section(text, start, end):
    if text.count(start) != 1:
        raise ValueError(f"Expected one section start {start!r}")
    return text.split(start, 1)[1].split(end, 1)[0]


def rows(block):
    out = []
    for line in block.splitlines():
        match = re.fullmatch(r"([A-Za-z][A-Za-z ]*[A-Za-z])\s+(\d+)", line.strip())
        if match and not match.group(1).startswith("Total "):
            out.append((match.group(1), int(match.group(2))))
    return out


def districts(pdf):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != SHA256:
        raise ValueError(f"Official 2026 book changed: {digest}")
    text = subprocess.run(
        ["pdftotext", "-f", "2", "-l", "2", "-raw", str(pdf), "-"],
        check=True, capture_output=True, text=True,
    ).stdout
    if "February 20, 2026" not in text and "2026 Distribution of Districts" not in text:
        raise ValueError("2026 distribution marker missing")
    buffalo = rows(section(text, "City of Buffalo\nWard Districts\n", "Total City of Buffalo 208"))
    lackawanna = rows(section(text, "City of Lackawanna\nWard Districts\n", "Total City of Lackawanna 20"))
    tonawanda_city = rows(section(text, "City of Tonawanda\nWard Districts\n", "Total City of Tonawanda 12"))
    towns = rows(section(text, "Total City of Tonawanda 12\n", "City of Buffalo 208\n"))
    if (sum(n for _, n in buffalo), sum(n for _, n in lackawanna),
        sum(n for _, n in tonawanda_city), sum(n for _, n in towns)) != (208, 20, 12, 412):
        raise ValueError("City/town subtotals do not match the official 2026 table")
    if (len(buffalo), len(lackawanna), len(tonawanda_city), len(towns)) != (9, 4, 4, 25):
        raise ValueError("Unexpected number of wards or towns")
    if "Erie County Total Districts 652" not in text:
        raise ValueError("County total marker missing")
    result = []
    for ward, n in buffalo:
        for number in range(1, n + 1):
            result.append(f"City of Buffalo {ward} Ward ED {number}")
    for city, grouped in (("Lackawanna", lackawanna), ("Tonawanda", tonawanda_city)):
        for ward, n in grouped:
            ward_number = {"First Ward": 1, "Second Ward": 2, "Third Ward": 3, "Fourth Ward": 4}[ward]
            for number in range(1, n + 1):
                result.append(f"City of {city} Ward {ward_number} ED {number}")
    for town, n in towns:
        for number in range(1, n + 1):
            result.append(f"Town of {town} ED {number}")
    if len(result) != 652 or len(set(result)) != 652:
        raise ValueError("Expected 652 unique district labels")
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pdf", type=Path)
    args = ap.parse_args()
    names = set(districts(args.pdf))
    doc = json.loads(COUNTY.read_text())
    recorded = {p["name"] for p in doc["precincts"]}
    if names != recorded:
        raise ValueError(f"District mismatch: book-only={sorted(names-recorded)}, record-only={sorted(recorded-names)}")
    if doc["totals"]["precincts"] != 652 or doc["totals"]["seats"] != 1304:
        raise ValueError("Current county inventory totals changed")
    print(f"Erie BOE 2026 book: 652/652 district labels match committee inventory; statuses unchanged")


if __name__ == "__main__":
    main()
