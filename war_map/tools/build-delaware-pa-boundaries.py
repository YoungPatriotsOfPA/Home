"""Build the 2026 Delaware County, PA overlay from county public records.

Inputs are the January PASDA GeoJSON (layer 9, EPSG:4326) and the county's
post-consolidation list converted with pdftotext -layout. Requires Shapely 2.
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from shapely import make_valid, set_precision, union_all
from shapely.geometry import mapping, shape
from shapely.strtree import STRtree

BASE = "https://maps.pasda.psu.edu/ArcGIS/rest/services/pasda/DelawareCounty/MapServer/9"
ROSTER = "https://delcopa.gov/sites/default/files/2026-01/2026-List-of-Delaware-County-Precincts-after-consolidations.pdf"
ORDER = "https://delcopa.gov/sites/default/files/2026-02/2026-Precinct-Consolidation-Overview-and-Maps-2-19-2026.pdf"

# The January GIS field has three typos. The full names identify the features.
CODE_BY_NAME = {
    "ALDAN PRECINCT WEST": "0100000W",
    "DARBY BOROUGH WARD 1 PRECINCT 2": "14001002",
    "DARBY BOROUGH WARD 2, PRECINCT 2": "14002002",
}
DIRECTIONAL_MERGES = {
    "17000000": ["1700000E", "1700000W"],
    "18000000": ["1800000N", "1800000S"],
    "46000000": ["46000UP", "46000LW", "46000LNX"],
}


def polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygon_parts(part)


def read_january(path):
    by_code = defaultdict(list)
    unlabeled = []
    for feature in json.loads(path.read_text())["features"]:
        properties = feature["properties"]
        code = properties["precinctid"].split("-")[0].strip()
        code = CODE_BY_NAME.get(properties["name"], code.zfill(8) if code.isdigit() else code)
        polygons = list(polygon_parts(make_valid(shape(feature["geometry"]))))
        if not code:
            unlabeled.extend(polygons)
            continue
        by_code[code].extend(polygons)
    if len(unlabeled) != 1:
        raise ValueError("Expected one unlabeled polygon in the January layer")
    return by_code, unlabeled[0]


def previous_code(code, label):
    if "-" in label:
        ward, precinct = map(int, label.split("-"))
        return f"{code[:2]}{ward:03}{precinct:03}"
    return f"{code[:-3]}{int(label):03}"


def read_current(path):
    current = {}
    for line in path.read_text().splitlines():
        row = re.match(r"^\s*([A-Z0-9]{7,8})-\d+\s+(.+?)\s+SD\d+\b", line)
        if not row:
            continue
        code, label = row.groups()
        if label.strip() == "ELIMINATED":
            continue
        name, *previous = re.split(r"\s+Prev\.\s*", label)
        former_codes = [code]
        if code in DIRECTIONAL_MERGES:
            former_codes = DIRECTIONAL_MERGES[code]
        elif previous:
            former_codes = [previous_code(code, item) for item in re.split(r"\s*&\s*", previous[0])]
        # A single precinct can appear on multiple rows for school-district splits.
        if code not in current or previous:
            current[code] = (" ".join(name.split()), former_codes)
    return current


def build(january, current, unlabeled):
    old_counts = Counter(old for _, codes in current.values() for old in codes)
    if len(current) != 383 or len(january) != 428 or old_counts != dict.fromkeys(january, 1):
        raise ValueError("Expected each of 428 former precincts to map to one of 383 current precincts")
    if Counter(len(codes) for _, codes in current.values()) != {1: 340, 2: 41, 3: 2}:
        raise ValueError("The crosswalk does not match the consolidation report")

    features, shapes = [], []
    for code, (name, old_codes) in sorted(current.items()):
        polygons = [part for old in old_codes for part in january[old]]
        geometry = union_all([set_precision(part, 0.0000001) for part in polygons])
        if geometry.is_empty or not geometry.is_valid or geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"Invalid precinct polygon for {code}")
        shapes.append(geometry)
        features.append({
            "type": "Feature",
            "properties": {"id": code, "name": name, "previous": old_codes},
            "geometry": mapping(geometry),
        })

    # The source contains a few minor slivers. Fail if any overlap reaches
    # 1% of either precinct's area, or 0.00000001 square degrees.
    tree = STRtree(shapes)
    for i, geometry in enumerate(shapes):
        for j in tree.query(geometry, predicate="intersects"):
            if j <= i:
                continue
            overlap = geometry.intersection(shapes[j]).area
            if overlap > min(0.00000001, 0.01 * min(geometry.area, shapes[j].area)):
                raise ValueError(f"Conflicting boundaries for {features[i]['properties']['id']} and {features[j]['properties']['id']}")
    return {
        "type": "FeatureCollection",
        "sources": [BASE, ROSTER, ORDER],
        "checked": "2026-12-01",
        "unlabeledSourceArea": mapping(set_precision(unlabeled, 0.0000001)),
        "features": features,
    }


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("january", type=Path)
    args.add_argument("current_text", type=Path)
    args.add_argument("output", type=Path)
    options = args.parse_args()
    old, unlabeled = read_january(options.january)
    data = build(old, read_current(options.current_text), unlabeled)
    options.output.write_text(json.dumps(data, separators=(",", ":")) + "\n")
