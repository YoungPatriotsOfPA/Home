#!/usr/bin/env python3
"""Check RI committee winners against the pinned SOS candidate workbook.

Usage: python3 war_map/tools/verify-ri-candidates.py --file /path/Candidates.xlsx
The official workbook can change. Review any new edition before updating the
recorded SHA-256 and county files; a candidate row alone is not a winner.
"""

import argparse
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


SOURCE = "https://vote.sos.ri.gov/Forms/elections/Reports/Candidates.xlsx"
SHA256 = "a843550e1d5130bb8298ec6d226f57d63008f3b77d1500750397456a0e445b80"
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ri_uncontested", ROOT / "tools/import-ri-uncontested.py")
ri_importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ri_importer)
house_spec = importlib.util.spec_from_file_location("ri_house", ROOT / "tools/import-ri-house-district-committees.py")
house_importer = importlib.util.module_from_spec(house_spec)
house_spec.loader.exec_module(house_importer)


def name(row):
    return " ".join(str(value).strip() for value in (row[1], row[2], row[0], row[3]) if value).upper()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True, help="Official RI SOS Candidates.xlsx")
    args = parser.parse_args()
    actual = hashlib.sha256(args.file.read_bytes()).hexdigest()
    if actual != SHA256:
        raise SystemExit(f"Workbook SHA-256 changed: {actual}; review the new source before updating county records")

    sheet = load_workbook(args.file, read_only=True, data_only=True).active
    rows = iter(sheet.values)
    header = next(rows)
    required = {5: "ELECTION DATE - NAME", 18: "PARTY", 19: "OFFICE", 25: "QBP", 26: "ON P.B", 28: "W.P", 32: "C/T FOR L.O"}
    for index, label in required.items():
        if header[index] != label:
            raise SystemExit(f"Unexpected workbook column {index}: {header[index]!r}; expected {label!r}")
    candidates = {}
    counts = Counter()
    for row in rows:
        if row[18] != "Republican" or row[19] not in ("REPUBLICAN TOWN COMMITTEE", "REPUBLICAN WARD COMMITTEE"):
            continue
        if row[5] != "09/09/2026 - STATEWIDE PRIMARY":
            continue
        key = name(row)
        if key in candidates:
            raise SystemExit(f"Duplicate GOP committee candidate name in workbook: {key}")
        candidates[key] = row
        counts[(row[32], str(row[28]))] += 1

    house_winners = house_importer.read_winners(args.file)
    recorded_house = {district: set() for district in house_winners}
    checked = 0
    recorded_direct = set()
    recorded_auto = set()
    for path in sorted((ROOT / "states/ri/committee").glob("*.json")):
        county = json.loads(path.read_text())
        for precinct in county["precincts"]:
            for seat in precinct["seats"]:
                if seat.get("source_url") != SOURCE or seat["status"] != "filled":
                    continue
                key = seat.get("holder", "").upper()
                if precinct["name"].startswith("House District "):
                    try:
                        district = int(precinct["name"].split()[2])
                    except (ValueError, IndexError):
                        raise SystemExit(f"{path.name}: malformed House district committee label") from None
                    if (district not in house_winners or
                            precinct["name"] != f"House District {district} Republican District Committee" or
                            county["county"] != house_importer.DISTRICTS[district][0] + " County" or
                            key not in house_winners[district] or key in recorded_house[district]):
                        raise SystemExit(f"{path.name}: {key} has an invalid or duplicate House district assignment")
                    recorded_house[district].add(key)
                    checked += 1
                    continue
                row = candidates.get(key)
                if row is None and precinct["name"] == "Richmond Republican Town Committee":
                    # The later SOS candidate summary printed some middle names
                    # in full; the pinned July workbook retains only initials.
                    matching = [r for r in candidates.values()
                                if r[32] == "RICHMOND"
                                and key.startswith(str(r[1]).upper() + " ")
                                and key.endswith(" " + str(r[0]).upper())
                                and (not r[2] or key.split()[1][0] == str(r[2])[0].upper())]
                    if len(matching) == 1:
                        row = matching[0]
                if row is None:
                    raise SystemExit(f"{path.name}: {key} absent from pinned workbook")
                if row[25] != "Yes" or row[26] != "No":
                    raise SystemExit(f"{path.name}: {key} not qualified/uncontested in pinned workbook")
                expected_county = ri_importer.TOWN_COUNTY[row[32]] + " County"
                expected_unit = ri_importer.precinct_name(row[32], row[19], row[20])
                if row[32] == "JOHNSTON":
                    expected_unit = f"Johnston Council District {int(row[20])}"
                if county["county"] != expected_county or (precinct["name"] != expected_unit and
                    not (expected_unit == "Burrillville Republican Town Committee" and
                         precinct["name"] == "Burrillville Republican Town Committee (townwide)")):
                    raise SystemExit(f"{path.name}: {key} assigned to the wrong county or town/ward")
                if row[28] != "Yes":
                    if row[28] is not None:
                        raise SystemExit(f"{path.name}: {key} marked as losing a primary")
                    # Uncontested local party-office candidates are declared
                    # elected under R.I. Gen. Laws § 17-15-11; W.P remains blank.
                    if name(row) in recorded_auto:
                        raise SystemExit(f"Automatically elected member counted twice: {name(row)}")
                    recorded_auto.add(name(row))
                else:
                    if name(row) in recorded_direct:
                        raise SystemExit(f"Winner counted twice in county files: {name(row)}")
                    recorded_direct.add(name(row))
                checked += 1
    direct = {key for key, row in candidates.items() if row[28] == "Yes"}
    if recorded_direct != direct:
        missing = sorted(direct - recorded_direct)
        extra = sorted(recorded_direct - direct)
        raise SystemExit(f"County files differ from explicit workbook winners: missing={missing}, extra={extra}")
    for district, names in house_winners.items():
        if recorded_house[district] != set(names):
            raise SystemExit(f"House {district} county seats differ from explicit workbook winners")
    # East Greenwich has a later November 5 clerk roster, which supersedes its
    # July candidate listing; every other qualified automatic election is listed.
    automatic = {key for key, row in candidates.items()
                 if row[25] == "Yes" and row[26] == "No" and row[28] is None
                 and row[32] != "EAST GREENWICH"}
    if recorded_auto != automatic:
        missing = sorted(automatic - recorded_auto)
        extra = sorted(recorded_auto - automatic)
        raise SystemExit(f"County files differ from automatic elections: missing={missing}, extra={extra}")
    print(f"Pinned RI workbook verified: {len(candidates)} GOP town/ward committee candidates")
    print(f"County filled seats checked: {checked}; explicit town/ward winners: {len(recorded_direct)}; House district winners: {sum(map(len, recorded_house.values()))}; uncontested automatic elections: {len(recorded_auto)}")
    for (town, won), count in sorted(counts.items()):
        print(f"{town}: Won Primary {won} = {count}")


if __name__ == "__main__":
    main()
