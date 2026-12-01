"""Build the county coverage index and the state's reference boundary files.

Input is the state's Election Day reporting PDF converted using pdftotext
-layout, plus county election-district GeoJSON from the PennMap layer.
Requires Shapely 2. County-specific overlays take precedence.
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from shapely import make_valid, set_precision, union_all
from shapely.geometry import mapping, shape
from shapely.strtree import STRtree

STATE_LAYER = "https://services3.arcgis.com/dBSpWiMm4bd648G0/arcgis/rest/services/Voting_Districts/FeatureServer/0"
STATE_REPORT = "https://www.pa.gov/content/dam/copapwp-pagov/en/vote/elections/pados_enrsupplementalboard_2026general.pdf"
CHECKED = "2026-12-01"
MUNICIPAL_LAYER = "https://mapservices.pasda.psu.edu/server/rest/services/pasda/PennDOT/MapServer/10"
REGISTRATION_SOURCE = "https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/voting-and-election-statistics/vrstat2026_g-9098-_20261110.txt"
WHOLE_MUNICIPAL_COUNTIES = {"Lackawanna", "Luzerne", "Westmoreland"}
GREENSBURG_GIS = "https://services.arcgis.com/ovPvGwAAJ4YassIM/ArcGIS/rest/services/Greensburg_Wards/FeatureServer/0"
MUNICIPAL_CLASS = {"BORO": "6", "CITY": "2", "TOWN": "5", "1TWP": "4", "2TWP": "4"}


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


def name_key(name):
    return re.sub(r"[^A-Z0-9]", "", name.upper().replace("MT ", "MOUNT "))


def municipality_input(source, registration_path, counties):
    units = defaultdict(list)
    for chunk in sorted(source.glob("muni-*.json")):
        for item in json.loads(chunk.read_text()):
            units[item["properties"]["COUNTY_NAM"].upper()].append(item)
    if set(units) != {county.upper() for county in counties}:
        raise ValueError("PennDOT municipal data must cover all 67 counties")
    registration = defaultdict(list)
    with registration_path.open() as stream:
        for row in csv.reader(stream):
            county = counties[int(row[2]) - 1].upper()
            registration[(county, row[25], name_key(row[26]))].append(row)
    return units, registration


def match_municipalities(county, features, units, registration, districts):
    """Map whole-municipality precincts using the current municipal outline."""
    current_labels = {code: name_key(label) for code, label in districts}
    source_polygons = [shape(feature["geometry"]) for feature in features]
    tree = STRtree(source_polygons)
    used = set()
    for item in units[county.upper()]:
        props = item["properties"]
        municipality = props["MUNICIPAL1"]
        rows = registration[(county.upper(), MUNICIPAL_CLASS[props["CLASS_OF_M"]], name_key(municipality))]
        # Registration rows without subdivision label fields describe whole municipalities.
        if len(rows) != 1 or any(rows[0][27:31]) or rows[0][31] != "0":
            continue
        municipal = shape(cleaned(item["geometry"]))
        code = rows[0][3]
        muni_key = name_key(municipality)
        candidates = []
        for index in tree.query(municipal, predicate="intersects"):
            precinct = source_polygons[index]
            label = features[index]["properties"]["name"]
            if index in used:
                continue
            agreement = municipal.intersection(precinct).area / max(municipal.area, precinct.area)
            old_name = name_key(label.removesuffix(" Voting District"))
            if old_name == muni_key and label.endswith(" Voting District") and agreement >= .995:
                candidates.append(index)
                continue
            if county not in WHOLE_MUNICIPAL_COUNTIES or current_labels.get(code) != muni_key:
                continue
            # The two November records establish the undivided precinct. The older
            # outline is used only to identify which display feature to replace.
            old_single_district = old_name in {muni_key, muni_key + "DISTRICT01"}
            if old_single_district and agreement >= .8:
                candidates.append(index)
        if len(candidates) != 1:
            continue
        index = candidates[0]
        used.add(index)
        features[index]["geometry"] = mapping(municipal)
        properties = features[index]["properties"]
        properties["municipalMatch"] = True
        properties["stateRegistrationCode"] = code
        if county in WHOLE_MUNICIPAL_COUNTIES:
            kind = {"2": "City", "4": "Township", "5": "Town", "6": "Borough"}[rows[0][25]]
            properties["name"] = f"{municipality.title()} {kind}"
    return len(used)


def apply_penn_township(features, local, units, registration):
    rows = registration[("WESTMORELAND", "4", "PENN")]
    if any(row[27] != "W" or row[29] != "P" for row in rows):
        raise ValueError("Expected only ward and precinct subdivisions for Penn Township")
    codes = {(int(row[28]), int(row[30])): row[3] for row in rows}
    local_features = local["features"]
    keys = {(item["properties"]["ward"], item["properties"]["precinct"]) for item in local_features}
    if len(local_features) != 11 or keys != codes.keys():
        raise ValueError("Penn Township map does not match the November registration records")

    township, = (item for item in units["WESTMORELAND"] if item["properties"]["MUNICIPAL1"] == "PENN"
                 and item["properties"]["CLASS_OF_M"].endswith("TWP"))
    municipal = shape(cleaned(township["geometry"]))
    outlines = [shape(cleaned(item["geometry"])) for item in local_features]
    union = union_all(outlines)
    if union.intersection(municipal).area < .995 * max(union.area, municipal.area):
        raise ValueError("Penn Township precincts do not align with the township outline")
    if sum(part.area for part in outlines) - union.area > .0001 * union.area:
        raise ValueError("Penn Township precinct outlines overlap")

    old = [item for item in features if item["properties"]["name"].startswith("PENN WARD ")]
    old_union = union_all([shape(item["geometry"]) for item in old])
    if len(old) != 12 or old_union.intersection(municipal).area < .995 * max(old_union.area, municipal.area):
        raise ValueError("Expected twelve former precincts inside Penn Township")
    features[:] = [item for item in features if item not in old]
    for item, outline in zip(local_features, outlines, strict=True):
        ward, precinct = item["properties"]["ward"], item["properties"]["precinct"]
        code = codes[ward, precinct]
        features.append({
            "type": "Feature",
            "properties": {
                "id": "42129" + code.zfill(6),
                "name": f"Penn Township Ward {ward} Precinct {precinct}",
                "stateRegistrationCode": code,
                "localMatch": True,
            },
            "geometry": mapping(outline),
        })
    return len(local_features)


def apply_greensburg_wards(features, ward_data, units, registration):
    rows_by_ward = defaultdict(list)
    for row in registration[("WESTMORELAND", "2", "GREENSBURG")]:
        if row[27] != "W":
            raise ValueError("Expected ward subdivisions for Greensburg")
        rows_by_ward[int(row[28])].append(row)

    ward_names = ["First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth"]
    outlines = {ward_names.index(item["properties"]["Ward"].split()[0]) + 1: shape(cleaned(item["geometry"]))
                for item in ward_data["features"]}
    if set(outlines) != set(rows_by_ward) or len(outlines) != len(ward_data["features"]):
        raise ValueError("Greensburg wards differ between county GIS and the November file")
    city, = (item for item in units["WESTMORELAND"] if item["properties"]["MUNICIPAL1"] == "GREENSBURG"
             and item["properties"]["CLASS_OF_M"] == "CITY")
    city_outline = shape(cleaned(city["geometry"]))
    union = union_all(list(outlines.values()))
    if union.intersection(city_outline).area < .99 * max(union.area, city_outline.area):
        raise ValueError("Greensburg ward outlines do not align with the city boundary")
    if sum(part.area for part in outlines.values()) - union.area > .0001 * union.area:
        raise ValueError("Greensburg ward outlines overlap")

    count = 0
    for ward, rows in sorted(rows_by_ward.items()):
        if len(rows) != 1:
            continue
        row, = rows
        if row[29:32] not in (["", "", "0"], ["P", "1", "0"]):
            continue
        code = row[3]
        feature, = (item for item in features
                    if item["properties"]["id"] == "42129" + code.zfill(6)
                    and item["properties"]["name"].startswith(f"GREENSBURG WARD {ward:02d}"))
        old = shape(feature["geometry"])
        if old.intersection(outlines[ward]).area < .5 * max(old.area, outlines[ward].area):
            raise ValueError(f"Greensburg Ward {ward} does not match the prior precinct's location")
        feature["geometry"] = mapping(outlines[ward])
        feature["properties"].update(name=f"Greensburg Ward {ward}" + (" Precinct 1" if row[29] else ""),
                                     stateRegistrationCode=code, localMatch=True, localSource="county ward GIS")
        count += 1
    return count


def build(source, report, output, registration_path=None, penn_township_path=None, greensburg_path=None):
    directory = json.loads((output / "november-2026.json").read_text())["counties"]
    counties = sorted(directory)
    counts = precinct_counts(report)
    if (penn_township_path or greensburg_path) and not registration_path:
        raise ValueError("Local boundary verification requires state registration records")
    if registration_path:
        units, registration = municipality_input(source, registration_path, counties)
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
        municipal_count = match_municipalities(county, features, units, registration, directory[county]["districts"]) if registration_path else 0
        sources = [STATE_LAYER, STATE_REPORT]
        if municipal_count:
            sources.extend([MUNICIPAL_LAYER, REGISTRATION_SOURCE])
        layer = {
            "type": "FeatureCollection",
            "sources": sources,
            "checked": CHECKED,
            "features": features,
        }
        local_count = 0
        if county == "Westmoreland" and penn_township_path:
            local = json.loads(penn_township_path.read_text())
            local_count = apply_penn_township(features, local, units, registration)
            layer["localSource"] = local["source"]
            layer["note"] = "Solid green outlines follow the official Penn Township ward map. All 11 precincts match the November 2026 registration file. Dashed shapes are older state reference boundaries. Solid blue outlines use July 2026 PennDOT municipal boundaries where the November records show a single precinct for the municipality."
        if county == "Westmoreland" and greensburg_path:
            greensburg = json.loads(greensburg_path.read_text())
            ward_count = apply_greensburg_wards(features, greensburg, units, registration)
            local_count += ward_count
            layer["wardSource"] = GREENSBURG_GIS
            township_note = "Penn Township’s 11 precincts and " if penn_township_path else ""
            layer["note"] = f"Solid green outlines follow official maps for {township_note}{ward_count} Greensburg wards with one precinct each. Dashed shapes are older state reference boundaries. Solid blue outlines use July 2026 PennDOT boundaries for whole-municipality precincts."
        write(output / file, layer)
        coverage[county] = {"status": "reference", "mapCount": len(features), "reportingCount": target, "file": file}
        if municipal_count:
            coverage[county]["municipalCount"] = municipal_count
        if local_count:
            coverage[county]["localCount"] = local_count
    write(output / "coverage.json", {"checked": CHECKED, "reportingSource": STATE_REPORT, "counties": coverage})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Folder of chunk-*.json ArcGIS GeoJSON feature arrays")
    parser.add_argument("report", type=Path, help="November district reporting PDF converted to text")
    parser.add_argument("output", type=Path, help="Site precinct directory")
    parser.add_argument("--registration", type=Path, help="November SURE precinct CSV, with PennDOT muni-*.json in the source directory")
    parser.add_argument("--penn-township", type=Path, help="Precincts extracted from the official Penn Township ward map")
    parser.add_argument("--greensburg-wards", type=Path, help="GeoJSON for the county’s Greensburg ward layer")
    args = parser.parse_args()
    build(args.source, args.report.read_text(), args.output, args.registration, args.penn_township, args.greensburg_wards)
