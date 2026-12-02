"""Rebuild precinct geometry from county-published consolidation crosswalks."""
import argparse
import json
import re
from pathlib import Path

from shapely import make_valid, set_precision, union_all
from shapely.geometry import LineString, mapping, shape
from shapely.ops import split

FAYETTE = "https://www.fayettecountypa.org/230/Election-Bureau"
WASHINGTON = "https://www.washingtoncopa.gov/elections"
WASHINGTON_DOCKET = "https://efile.ctrack.washingtoncourts.us/portal/court/3d764b2a-2faa-4613-aac6-7da3b06325f4/case/6c778257-0b4a-4c3c-ad9a-cdd7c6208756"
DONORA_MAP = "https://web.archive.org/web/20260430040210id_/https://donoraboro.org/wp-content/uploads/2026/04/NewPrecincts.jpg"
# Trace of the dividing line in the borough’s exhibit, aligned to ten shared
# vertices in the county GIS. Both ends extend beyond former Precinct 4.
DONORA_SPLIT = [
    (-79.8731101, 40.1802091), (-79.8724899, 40.1799646),
    (-79.8689653, 40.1787482), (-79.8670709, 40.1784132),
    (-79.8657352, 40.1778894), (-79.8630034, 40.1778558),
    (-79.8621069, 40.1763849), (-79.8610897, 40.1755308),
]
FAYETTE_GROUPS = {
    "Brownsville Borough Precinct 1": ["BROWNSVILLE WARD 01", "BROWNSVILLE WARD 03"],
    "Connellsville City Precinct 2": ["CONNELLSVILLE WARD 02", "CONNELLSVILLE WARD 03"],
    "Connellsville City Precinct 3": ["CONNELLSVILLE WARD 04"],
    "German Township Precinct 1": ["GERMAN DISTRICT 01", "GERMAN DISTRICT 03"],
    "German Township Precinct 2": ["GERMAN DISTRICT 02", "GERMAN DISTRICT 04"],
    "Luzerne Township Precinct 2": ["LUZERNE DISTRICT 02", "LUZERNE DISTRICT 04"],
    "Menallen Township Precinct 2": ["MENALLEN DISTRICT 02", "MENALLEN DISTRICT 03"],
    "North Union Township Precinct 1": ["NORTH UNION DISTRICT 01", "NORTH UNION DISTRICT 05"],
    "Redstone Township Precinct 1": ["REDSTONE DISTRICT 01", "REDSTONE DISTRICT 03"],
    "Redstone Township Precinct 2": ["REDSTONE DISTRICT 02", "REDSTONE DISTRICT 04"],
    "Uniontown City Precinct 1": ["UNIONTOWN WARD 01", "UNIONTOWN WARD 02"],
    "Uniontown City Precinct 2": ["UNIONTOWN WARD 05", "UNIONTOWN WARD 06"],
    "Uniontown City Precinct 5": ["UNIONTOWN WARD 07"],
}
WASHINGTON_GROUPS = {
    "California 1": ("California Borough", ["1", "2"]),
    "Charleroi 1": ("Charleroi Borough", ["2", "4"]),
    "Charleroi 2": ("Charleroi Borough", ["3", "6"]),
    "Cross Creek 1": ("Cross Creek Township", ["1", "2", "3"]),
    "Fallowfield 2": ("Fallowfield Township", ["2", "4"]),
    "Independence 1": ("Independence Township", ["1", "2"]),
    "Monongahela Ward 2": ("Monongahela City", ["2-1", "2-3"]),
    "Monongahela Ward 3": ("Monongahela City", ["3-1", "3-2"]),
    "Mount Pleasant 2": ("Mount Pleasant Township", ["2", "3", "4"]),
    "Robinson 1": ("Robinson Township", ["1", "2", "3"]),
    "Smith 1": ("Smith Township", ["1", "5"]),
    "Smith 2": ("Smith Township", ["2", "4", "7"]),
    "Smith 3": ("Smith Township", ["3", "6"]),
    "Union 2": ("Union Township", ["2", "4"]),
    "Washington Ward 6": ("Washington City", ["6-1", "6-3"]),
    "Washington Ward 7 Precinct 1": ("Washington City", ["7-1", "7-3"]),
    "West Finley 1": ("West Finley Township", ["1", "2"]),
}


def polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygon_parts(part)


def dissolve(items):
    parts = [set_precision(part, 0.000001)
             for item in items for part in polygon_parts(make_valid(shape(item["geometry"])))]
    result = union_all(parts)
    if not result.is_valid or result.is_empty or result.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError("Invalid or empty geometry")
    return mapping(result)


def feature(name, items):
    identifier = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return {
        "type": "Feature",
        "properties": {"id": identifier, "name": name},
        "geometry": dissolve(items),
    }


def build_fayette(reference):
    rows = {item["properties"]["name"]: item for item in reference["features"]}
    if len(rows) != 78:
        raise ValueError("Expected 78 Fayette reference shapes")
    # The county's 66-precinct November list has no Seven Springs precinct.
    fragment = rows.pop("SEVEN SPRINGS Voting District")
    result = [feature(name, [rows.pop(old) for old in prior])
              for name, prior in FAYETTE_GROUPS.items()]
    for name, item in rows.items():
        result.append(feature(name.replace(" Voting District", "").title(), [item]))
    return result, dissolve([fragment])


def build_washington(source):
    rows = {(item["properties"]["munic"], item["properties"]["district_n"]): item for item in source["features"]}
    if len(rows) != 180:
        raise ValueError("Expected 180 former Washington precincts")
    former_fourth = shape(dissolve([rows.pop(("Donora Borough", "4"))]))
    halves = sorted(split(former_fourth, LineString(DONORA_SPLIT)).geoms, key=lambda part: part.centroid.y)
    if len(halves) != 2 or union_all(halves).symmetric_difference(former_fourth).area > 1e-10:
        raise ValueError("Expected the mapped line to partition former Donora Precinct 4")
    donora = []
    for number, former, portion in ((1, ("1", "2"), halves[0]), (2, ("5", "7"), halves[1])):
        parts = [rows.pop(("Donora Borough", old)) for old in former]
        linked = shape(dissolve(parts)).boundary.intersection(portion.boundary).length
        if linked < .001:
            raise ValueError(f"Expected former Precinct 4 portion to adjoin Donora {number}")
        district = feature(f"Donora {number}", [*parts, {"geometry": mapping(portion)}])
        district["properties"]["localSource"] = "boundary traced from the borough’s map"
        donora.append(district)
    result = [feature(name, [rows.pop((muni, number)) for number in prior])
              for name, (muni, prior) in WASHINGTON_GROUPS.items()]
    for (muni, number), item in rows.items():
        result.append(feature(f"{muni} Precinct {number}", [item]))
    return result + donora


def write(path, features, excluded, sources, expected, status, note):
    if len(features) != expected or len({f["properties"]["id"] for f in features}) != expected:
        raise ValueError(f"Unexpected shape count for {path.stem}: {len(features)}")
    data = {
        "type": "FeatureCollection",
        "checked": "2026-12-01",
        "sources": sources,
        "coverage": status,
        "note": note,
        "features": sorted(features, key=lambda f: f["properties"]["name"]),
        "unlabeledSourceArea": excluded,
    }
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("washington_source", type=Path, help="County's 180-precinct GIS GeoJSON")
    parser.add_argument("precinct_dir", type=Path)
    args = parser.parse_args()

    fayette = json.loads((args.precinct_dir / "reference" / "fayette.geojson").read_text())
    features, excluded = build_fayette(fayette)
    write(args.precinct_dir / "fayette-boundaries.geojson", features, excluded,
          [fayette["sources"][0], FAYETTE], 66, "verified",
          "The 2026 county consolidation and renumbering list was applied to the former precinct polygons. The hatched Seven Springs area has no Fayette precinct code in the November polling list.")

    washington = json.loads(args.washington_source.read_text())
    features = build_washington(washington)
    write(args.precinct_dir / "washington-boundaries.geojson", features, None,
          [washington["url"], WASHINGTON, WASHINGTON_DOCKET, DONORA_MAP], 156, "verified",
          "The county’s published 2026 mergers were applied to its former GIS precincts. Donora 1 and 2 include the two portions of former Precinct 4 shown in the borough’s published map. The dividing line is digitized from that map and is approximate at street or parcel scale. The public docket lists the March 30 order and exhibits under CV-2026-01744.")
