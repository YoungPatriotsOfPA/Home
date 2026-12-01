"""Build the current county overlays from public ArcGIS GeoJSON features.

Inputs are the county feature arrays in EPSG:4326 and the November directory.
The expected precinct totals come from Pennsylvania's Nov. 6 reporting PDF.
Requires Shapely 2.
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from shapely import make_valid, set_precision, union_all
from shapely.geometry import mapping, shape

STATE_REPORT = "https://www.pa.gov/content/dam/copapwp-pagov/en/vote/elections/pados_enrsupplementalboard_2026general.pdf"
SOURCES = {
    "Allegheny": (
        1327, "MWD_PAD_1",
        "https://services1.arcgis.com/vdNDkVykv9vEWFX4/arcgis/rest/services/Allegheny_County_Election_Districts/FeatureServer/0",
    ),
    "Berks": (
        202, "PREC_ID",
        "https://services3.arcgis.com/dGYe1jDYrTw1wwpc/ArcGIS/rest/services/Berks_County_Election_Precincts_Public/FeatureServer/0",
    ),
    "Montgomery": (
        428, "Precinct_Number",
        "https://gis.montcopa.org/arcgis/rest/services/Voters/Montgomery_County_Voting_Districts/FeatureServer/1",
    ),
    "Philadelphia": (
        1703, "division_num",
        "https://services.arcgis.com/fLeGjb7u4uXqeF9q/arcgis/rest/services/Political_Divisions/FeatureServer/0",
    ),
    "Bucks": (
        304, "precinctid",
        "https://services3.arcgis.com/SP47Tddf7RK32lBU/arcgis/rest/services/Bucks_County_Voting_Precincts/FeatureServer/0",
    ),
    "Chester": (
        230, "PRECINCTID",
        "https://services.arcgis.com/G4S1dGvn7PIgYd6Y/arcgis/rest/services/ElectionPollingPlaces/FeatureServer/1",
    ),
    "Crawford": (
        61, "PRECINCT_NAME",
        "https://gis.crawfordcountypa.net/arcgis/rest/services/Open_Data/FeatureServer/3",
    ),
    "Cumberland": (
        118, "District",
        "https://services1.arcgis.com/1Cfo0re3un0w6a30/arcgis/rest/services/Voting_Precincts/FeatureServer/0",
    ),
    "Dauphin": (
        158, "PRECINCT_I",
        "https://services2.arcgis.com/EEtiX55QzkHKYQKY/arcgis/rest/services/DC_VotingDistricts/FeatureServer/0",
    ),
    "Forest": (
        9, "MCN",
        "https://maps.pasda.psu.edu/ArcGIS/rest/services/pasda/ForestCounty/MapServer/5",
    ),
    "Lancaster": (
        241, "VR_DISTRICT",
        "https://services1.arcgis.com/I6XnrlnguPDoEObn/ArcGIS/rest/services/VotingDistricts/FeatureServer/1",
    ),
    "Monroe": (
        55, "precinctid",
        "https://services6.arcgis.com/AISpg3PNp6bMI13R/arcgis/rest/services/ElectionGeography_public_5f2acfab30e74ed7b79c7ed270b96f8a/FeatureServer/1",
    ),
    "Northampton": (
        155, "PRECINCTID",
        "https://gis.northamptoncounty.org/arcgisweb/rest/services/ElectionAdmin/ElectoralDistricts/MapServer/9",
    ),
    "Pike": (
        17, "LABEL",
        "https://services6.arcgis.com/xIGA1KfsQZHmSD90/arcgis/rest/services/Pike_County_Voting_Districts/FeatureServer/0",
    ),
    "York": (
        162, "PRECINCT_ID",
        "https://arcweb1.ycpc.org/server/rest/services/OPEN_DATA/DIST_Precinct/FeatureServer/0",
    ),
}
# Verify the GIS corrections against the November state polling-place codes.
BERKS_CODES = {
    "EXETER 10-1": "430010", "EXETER 10-2": "430010",
    "PERRY 1-1": "700001", "PERRY 1-2": "700001",
    "ROCKLAND 2": "750002", "SINKING SPRING 2": "790002",
}
MONTGOMERY_CODES = {"MONTGOMERY 3": "460003", "MONTGOMERY 7": "460007"}


def normalized_label(county, value):
    label = value.upper().strip()
    if county == "Crawford":
        label = re.sub(r"^(E|N|S) ", lambda match: {"E": "EAST ", "N": "NORTH ", "S": "SOUTH "}[match[1]], label)
        label = label.replace("BLOOMING VAL.", "BLOOMING VALLEY").replace("CAMBRIDGE SPG", "CAMBRIDGE SPRINGS")
        label = label.replace("VENANGOBORO", "VENANGO BORO")
        label = re.sub(r"(?<=\d)(ST|ND|RD|TH)\b", "", label)
        label = re.sub(r"\b(WARD|DISTRICT)\b", "", label)
        label = re.sub(r"(?<!VENANGO)(?<!WOODCOCK) TWP$", "", label)
    if county == "Forest":
        label = label.replace("TOWNSHIP", "TWP").replace("BOROUGH", "BORO")
    if county == "Pike":
        label = label.replace("BOROUGH", "BORO").replace("TOWNSHIP", "TWP")
        if not label.startswith(("MILFORD", "MATAMORAS")):
            label = label.replace(" TWP", "")
    return re.sub(r"[^A-Z0-9]", "", label)


LAYER_NOTES = {
    "Bucks": "County GIS shows 304 whole precincts. The state polling file lists extra school-district subcodes for Hilltown Fairhill 2 and New Britain West 2.",
    "Lancaster": "The county GIS and polling-place files match, including Lancaster City’s 7th Ward, 8th Precinct school-district portions.",
    "York": "The county GIS and the state reporting count both include two portions of Jackson District 1. The polling-place list uses one code for both.",
}


def county_code(county, row, code_field):
    code = row[code_field]
    if county == "Montgomery":
        if code is None:
            return MONTGOMERY_CODES[row["Sure_System_Name"]]
        if str(code).isdigit():
            return str(code).zfill(6)
    if county == "Berks":
        if code == 0 and row["NAME"] == "ADAMSTOWN 1":
            # The Berks GIS contains a municipal fragment with no Berks polling code.
            return None
        return BERKS_CODES.get(row["NAME"], str(code))
    if county in {"Bucks", "Northampton"}:
        return str(code).split("-")[0]
    if county == "Monroe":
        return re.sub(r"-(?=[A-Z]$)", "", str(code))
    if county == "Lancaster":
        district, _, split = str(code).partition(".")
        return district.zfill(4) + (f"-{split}" if split and split != "0" else "")
    if county == "Dauphin":
        if row["MCD_NAME"] == "SUSQUEHANNA TWP":
            return f"56{int(row['NAME2'].split()[-1]):02}00"
        return {"190201": "190200", "230300": "230200"}.get(code, code)
    if county == "York":
        return code if code.startswith("330001-") else code.split("-")[0]
    return str(code)


def polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygon_parts(part)


def build(county, source, polling_sites):
    expected, code_field, url = SOURCES[county]
    precincts = {}
    for *_, codes in polling_sites:
        for code, name in codes:
            if code in precincts and precincts[code] != name:
                raise ValueError(f"Conflicting labels for {county} precinct {code}")
            precincts[code] = name
    if county == "Bucks":
        for code in ("15022A", "26022A"):
            if code not in precincts or code[:-1] not in precincts:
                raise ValueError(f"Missing expected school-district split {code}")
            del precincts[code]
    if county == "York":
        jackson = precincts.pop("330001")
        precincts.update({f"330001-{split}": f"{jackson} (GIS portion {split})" for split in (1, 2)})

    label_codes = {normalized_label(county, name): code for code, name in precincts.items()}
    groups = defaultdict(list)
    excluded = []
    for feature in source:
        code = county_code(county, feature["properties"], code_field)
        if county in {"Crawford", "Forest", "Pike"}:
            code = label_codes.get(normalized_label(county, code), code)
        parts = polygon_parts(make_valid(shape(feature["geometry"])))
        polygons = [set_precision(part, 0.0000001) for part in parts]
        if code is None:
            excluded.extend(polygons)
        else:
            groups[code].extend(polygons)

    if len(groups) != expected or groups.keys() != precincts.keys():
        raise ValueError(f"{county}: missing {precincts.keys() - groups.keys()}, extra {groups.keys() - precincts.keys()}")

    features = []
    for code, parts in sorted(groups.items()):
        geometry = union_all(parts)
        if geometry.is_empty or not geometry.is_valid or geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"Invalid geography for {county} precinct {code}")
        name = precincts[code]
        if county == "Philadelphia":
            name = f"Ward {int(code[:2])}, Division {int(code[2:])}"
        features.append({
            "type": "Feature",
            "properties": {"id": code, "name": name},
            "geometry": mapping(geometry),
        })

    dataset = {
        "type": "FeatureCollection",
        "sources": [url, STATE_REPORT],
        "checked": "2026-12-01",
        "features": features,
    }
    if county in LAYER_NOTES:
        dataset["note"] = LAYER_NOTES[county]
    if excluded:
        dataset["unlabeledSourceArea"] = mapping(union_all(excluded))
    return dataset


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path, help="Folder containing <County>.json arrays of ArcGIS GeoJSON features")
    parser.add_argument("precinct_dir", type=Path, help="Directory containing november-2026.json and receiving overlays")
    parser.add_argument("counties", nargs="*", metavar="COUNTY")
    args = parser.parse_args()
    directory = json.loads((args.precinct_dir / "november-2026.json").read_text())
    for county in args.counties or SOURCES:
        source = json.loads((args.source_dir / f"{county}.json").read_text())
        if isinstance(source, dict):
            source = source["features"]
        layer = build(county, source, directory["counties"][county]["pollingSites"])
        output = args.precinct_dir / f"{county.lower()}-boundaries.geojson"
        output.write_text(json.dumps(layer, separators=(",", ":")) + "\n")
        print(f"{county}: {len(layer['features'])} precinct boundaries")
