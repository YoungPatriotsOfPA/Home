"""Build the current county overlays from public ArcGIS GeoJSON features.

Inputs are the county feature arrays in EPSG:4326 and the November directory.
The expected precinct totals come from Pennsylvania's Nov. 6 reporting PDF.
Requires Shapely 2.
"""
import argparse
import json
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
}
# Verify the GIS corrections against the November state polling-place codes.
BERKS_CODES = {
    "EXETER 10-1": "430010", "EXETER 10-2": "430010",
    "PERRY 1-1": "700001", "PERRY 1-2": "700001",
    "ROCKLAND 2": "750002", "SINKING SPRING 2": "790002",
}
MONTGOMERY_CODES = {"MONTGOMERY 3": "460003", "MONTGOMERY 7": "460007"}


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
    groups = defaultdict(list)
    excluded = []
    for feature in source:
        code = county_code(county, feature["properties"], code_field)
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
    if excluded:
        dataset["unlabeledSourceArea"] = mapping(union_all(excluded))
    return dataset


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path, help="Folder containing <County>.json arrays of ArcGIS GeoJSON features")
    parser.add_argument("precinct_dir", type=Path, help="Directory containing november-2026.json and receiving overlays")
    args = parser.parse_args()
    directory = json.loads((args.precinct_dir / "november-2026.json").read_text())
    for county in SOURCES:
        source = json.loads((args.source_dir / f"{county}.json").read_text())
        layer = build(county, source, directory["counties"][county]["pollingSites"])
        output = args.precinct_dir / f"{county.lower()}-boundaries.geojson"
        output.write_text(json.dumps(layer, separators=(",", ":")) + "\n")
        print(f"{county}: {len(layer['features'])} precinct boundaries")
