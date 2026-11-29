#!/usr/bin/env python3
"""Verify Pepin County's 2026 party election-district inventory.

Download the County Clerk's April 7, 2026 Type D polling notice from
https://www.co.pepin.wi.us/election and run:

    python3 -I war_map/tools/verify-pepin-wi-districts.py notice.docx

Wis. Stat. § 8.17(1)(b) assigns one committeeman or committeewoman to each
town, village, or city below 7,500 population. This checks the municipality
labels only; it never establishes occupants or vacancies. Recheck the law,
population threshold, and notice when refreshing the election cycle.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[1]
COUNTY = ROOT / "states/wi/committee/pepin-county.json"
NOTICE_SHA256 = "156bdd29bd78b5fd686f2a84b08764faf6a70571396b6fc307ed8705fa469149"
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def notice_municipalities(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != NOTICE_SHA256:
        raise ValueError(f"Official April 2026 notice changed: {digest}")
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    paragraphs = ["".join(node.text or "" for node in p.findall(".//w:t", NS))
                  for p in root.findall(".//w:p", NS)]
    if not any("Spring Election to be held on April 7, 2026" in p for p in paragraphs):
        raise ValueError("Not the April 7, 2026 polling notice")
    names = []
    for paragraph in paragraphs:
        match = re.fullmatch(r"(TOWN|VILLAGE|CITY) OF ([A-Z]+)(?: - WARDS? .*)?", paragraph.strip())
        if match:
            names.append(f"{match.group(1).title()} of {match.group(2).title()}")
    if len(names) != 11 or len(set(names)) != 11:
        raise ValueError(f"Expected 11 distinct Pepin municipalities, found {names}")
    return set(names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notice_docx", type=Path)
    args = parser.parse_args()
    source = notice_municipalities(args.notice_docx)
    county = json.loads(COUNTY.read_text())
    recorded = {p["name"] for p in county["precincts"]}
    if source != recorded:
        raise ValueError(f"Municipality mismatch: source-only={sorted(source-recorded)}, "
                         f"inventory-only={sorted(recorded-source)}")
    if any(len(p["seats"]) != 1 or p["seats"][0]["status"] != "unknown"
           for p in county["precincts"]):
        raise ValueError("District seat count or occupancy changed; review a party source")
    print("Pepin 2026 clerk notice: 11/11 statutory election-district labels match; "
          "all occupancy remains unverified")


if __name__ == "__main__":
    main()
