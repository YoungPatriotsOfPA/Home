"""Build the county coverage index and the state's reference boundary files.

Input is the state's Election Day reporting PDF converted using pdftotext
-layout, plus county election-district GeoJSON from the PennMap layer.
Requires Shapely 2. County-specific overlays take precedence.
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from shapely import make_valid, set_precision, union_all
from shapely.geometry import mapping, shape

STATE_LAYER = "https://services3.arcgis.com/dBSpWiMm4bd648G0/arcgis/rest/services/Voting_Districts/FeatureServer/0"
STATE_REPORT = "https://www.pa.gov/content/dam/copapwp-pagov/en/vote/elections/pados_enrsupplementalboard_2026general.pdf"
CHECKED = "2026-12-01"


def precinct_counts(report):
    pattern = r"^([A-Za-z]+)\s+([\d,]+)\s+([\d,]+)\s+100\.00%"
    rows = {name.upper(): int(count.replace(",", ""))
            for name, count, reported in re.findall(pattern, report, re.M)
            if count == reported}
    rows.pop("STATEWIDE", None)
    if len(rows) != 67 or sum(rows.values()) != 9065:
        raise ValueError("Expected 67 counties and 9,065 precincts in the November report")
    return rows


def polygons(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygons(part)


def cleaned(geometry):
    parts = polygons(make_valid(shape(geometry)))
    result = union_all([set_precision(part, 0.000001) for part in parts])
    if not result.is_valid or result.is_empty or result.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError("Invalid display geometry")
    return mapping(result)


def write(path, data):
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n")


def build(source, report, output):
    directory = json.loads((output / "november-2026.json").read_text())["counties"]
    counties = sorted(directory)
    counts = precinct_counts(report)
    fips = {f"42{2 * index + 1:03}": county for index, county in enumerate(counties)}
    grouped = defaultdict(list)
    for chunk in sorted(source.glob("chunk-*.json")):
        for item in json.loads(chunk.read_text()):
            geo_id = item["properties"]["GEOID"]
            county = fips.get(geo_id[:5])
            if county:
                grouped[county].append(item)
    if grouped.keys() != directory.keys():
        raise ValueError("The reference data must cover all 67 Pennsylvania counties")

    reference = output / "reference"
    reference.mkdir(exist_ok=True)
    coverage = {}
    for county in counties:
        current_path = output / f"{county.lower()}-boundaries.geojson"
        target = counts[county.upper()]
        if current_path.exists():
            current = json.loads(current_path.read_text())
            mapped = len(current["features"])
            status = current.get("coverage", "verified")
            if status == "verified" and mapped != target:
                raise ValueError(f"{county} has {mapped} shapes and {target} reporting precincts")
            coverage[county] = {"status": status, "mapCount": mapped, "reportingCount": target, "file": current_path.name}
            continue

        features = []
        seen = set()
        for item in sorted(grouped[county], key=lambda f: f["properties"]["GEOID"]):
            properties = item["properties"]
            code = properties["GEOID"]
            if code in seen:
                raise ValueError(f"Duplicate state GIS ID {code}")
            seen.add(code)
            features.append({
                "type": "Feature",
                "properties": {"id": code, "name": properties["NAME"]},
                "geometry": cleaned(item["geometry"]),
            })

        file = f"reference/{county.lower()}.geojson"
        write(output / file, {
            "type": "FeatureCollection",
            "sources": [STATE_LAYER, STATE_REPORT],
            "checked": CHECKED,
            "features": features,
        })
        coverage[county] = {"status": "reference", "mapCount": len(features), "reportingCount": target, "file": file}
    write(output / "coverage.json", {"checked": CHECKED, "reportingSource": STATE_REPORT, "counties": coverage})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Folder of chunk-*.json ArcGIS GeoJSON feature arrays")
    parser.add_argument("report", type=Path, help="November district reporting PDF converted to text")
    parser.add_argument("output", type=Path, help="Site precinct directory")
    args = parser.parse_args()
    build(args.source, args.report.read_text(), args.output)
