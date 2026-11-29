#!/usr/bin/env python3
"""Report or import RI 2026 automatically elected GOP local committee members.

The pinned SOS workbook marks these candidates QBP=Yes, On P.B=No, W.P blank.
R.I. Gen. Laws § 17-15-11 declares uncontested party committee candidates
elected without printing their names on the primary ballot. This imports an
election snapshot, not a current membership or authorized vacancy count.

Usage:
  python3 war_map/tools/import-ri-uncontested.py --file Candidates.xlsx --checked-at 2026-11-28
  python3 war_map/tools/import-ri-uncontested.py --file Candidates.xlsx --checked-at 2026-11-28 --write
"""

import argparse
import hashlib
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://vote.sos.ri.gov/Forms/elections/Reports/Candidates.xlsx"
SHA256 = "a843550e1d5130bb8298ec6d226f57d63008f3b77d1500750397456a0e445b80"
RULE = "https://webserver.rilegislature.gov/Statutes/TITLE17/17-15/17-15-11.htm"
GUIDE = "https://vote.sos.ri.gov/Forms/Elections/Guides/2026RunforOffice.pdf"

# R.I. Gen. Laws §§ 42-3-1 through 42-3-5 define county membership.
COUNTY_TOWNS = {
    "Bristol": "BARRINGTON BRISTOL WARREN",
    "Kent": "COVENTRY EAST_GREENWICH WARWICK WEST_GREENWICH WEST_WARWICK",
    "Newport": "JAMESTOWN LITTLE_COMPTON MIDDLETOWN NEWPORT PORTSMOUTH TIVERTON",
    "Providence": "BURRILLVILLE CENTRAL_FALLS CRANSTON CUMBERLAND EAST_PROVIDENCE FOSTER GLOCESTER JOHNSTON LINCOLN NORTH_PROVIDENCE NORTH_SMITHFIELD PAWTUCKET PROVIDENCE SCITUATE SMITHFIELD WOONSOCKET",
    "Washington": "CHARLESTOWN EXETER HOPKINTON NARRAGANSETT NEW_SHOREHAM NORTH_KINGSTOWN RICHMOND SOUTH_KINGSTOWN WESTERLY",
}
TOWN_COUNTY = {town.replace("_", " "): county
               for county, towns in COUNTY_TOWNS.items()
               for town in towns.split()}
assert len(TOWN_COUNTY) == 39


def candidate_name(row):
    return " ".join(str(value).strip() for value in (row[1], row[2], row[0], row[3]) if value).upper()


def precinct_name(town, office, district):
    label = town.title()
    if office == "REPUBLICAN WARD COMMITTEE":
        if not str(district).isdigit():
            raise ValueError(f"Missing ward for {town}: {district!r}")
        return f"{label} Ward {int(district)} Republican Ward Committee"
    return f"{label} Republican Town Committee"


def read_candidates(path):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != SHA256:
        raise ValueError(f"Workbook SHA-256 changed: {actual}; review before importing")
    sheet = load_workbook(path, read_only=True, data_only=True).active
    rows = iter(sheet.values)
    header = next(rows)
    for index, label in {5: "ELECTION DATE - NAME", 18: "PARTY", 19: "OFFICE", 20: "DIST#", 25: "QBP", 26: "ON P.B", 28: "W.P", 32: "C/T FOR L.O"}.items():
        if header[index] != label:
            raise ValueError(f"Unexpected column {index}: {header[index]!r}")
    result = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row[5] != "09/09/2026 - STATEWIDE PRIMARY" or row[18] != "Republican":
            continue
        if row[19] not in ("REPUBLICAN TOWN COMMITTEE", "REPUBLICAN WARD COMMITTEE"):
            continue
        town = row[32]
        if town not in TOWN_COUNTY:
            raise ValueError(f"Unknown town in workbook: {town!r}")
        if row[25] == "Yes" and row[26] == "No" and row[28] is None:
            result[TOWN_COUNTY[town]][precinct_name(town, row[19], row[20])].append(candidate_name(row))
    for precincts in result.values():
        for label, names in precincts.items():
            if len(names) != len(set(names)):
                raise ValueError(f"Duplicate candidate name in {label}")
    return result


def update_county(county, precincts, checked_at, write):
    path = ROOT / "states/ri/committee" / (county.lower() + "-county.json")
    data = json.loads(path.read_text())
    existing = {p["name"] for p in data["precincts"]}
    additions = []
    for label, names in sorted(precincts.items()):
        # A later clerk roster or previously reconciled result takes precedence.
        if label in existing:
            continue
        additions.append({"name": label, "seats": [
            {"seat": "Member", "status": "filled", "holder": name,
             "source_url": SOURCE, "source_checked_at": checked_at}
            for name in sorted(names)]})
    count = sum(len(p["seats"]) for p in additions)
    print(f"{county}: {len(additions)} new town/ward lists, {count} automatically elected members; "
          f"{len(precincts) - len(additions)} existing lists preserved")
    if not write or not additions:
        return
    data["precincts"].extend(additions)
    data["precincts"].sort(key=lambda p: p["name"])
    totals = data["totals"]
    totals["precincts"] += len(additions)
    totals["seats"] += count
    totals["filled"] += count
    source_urls = {s["url"] for s in data["sources"]}
    new_sources = [
        {"url": SOURCE, "title": "Rhode Island Secretary of State 2026 Candidates workbook, last modified July 30, 2026; qualified local GOP committee candidates omitted from the primary ballot", "type": "candidate_results_export", "as_of": "2026-07-30", "sha256": SHA256},
        {"url": RULE, "title": "R.I. Gen. Laws § 17-15-11: uncontested local party committee candidates are declared elected without a ballot contest", "type": "rules", "as_of": checked_at},
        {"url": GUIDE, "title": "Rhode Island Department of State 2026 Run for Office Guide, page 15: party-office candidates are automatically elected when qualified candidates do not exceed seats", "type": "rules", "as_of": checked_at},
        {"url": f"https://webserver.rilegislature.gov/Statutes/TITLE42/42-3/42-3-{['Newport','Providence','Washington','Bristol','Kent'].index(county)+1}.htm", "title": f"R.I. Gen. Laws § 42-3-{['Newport','Providence','Washington','Bristol','Kent'].index(county)+1}: {county} County municipalities", "type": "county_mapping", "as_of": checked_at},
    ]
    data["sources"].extend(s for s in new_sources if s["url"] not in source_urls)
    data["coverage"] = "partial"
    data["checked_at"] = checked_at
    data["coverage_note"] = (data.get("coverage_note", "") + " " if data.get("coverage_note") else "") + f"{count} additional September 2026 automatically elected members are identified in {len(additions)} town/ward lists. Authorized capacities, unlisted municipalities, and subsequent membership changes are unverified; no vacancy is inferred."
    data["notes"] = (data.get("notes", "") + " " if data.get("notes") else "") + "The pinned July 30 SOS workbook has QBP=Yes, On P.B=No, W.P blank for these named local party-office candidates. R.I. Gen. Laws § 17-15-11 and the 2026 Department of State candidate guide establish automatic election in an uncontested race. This is a September election snapshot, not a later clerk membership roster."
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--checked-at", required=True, help="YYYY-MM-DD")
    parser.add_argument("--write", action="store_true", help="Apply additions; default is dry run")
    args = parser.parse_args()
    checked = date.fromisoformat(args.checked_at)
    if checked > date.today() or checked < date(2026, 7, 30):
        parser.error("--checked-at must be between the workbook date and today")
    candidates = read_candidates(args.file)
    for county in COUNTY_TOWNS:
        update_county(county, candidates.get(county, {}), args.checked_at, args.write)


if __name__ == "__main__":
    main()
