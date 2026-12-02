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
from shapely.geometry import LineString, Point, mapping, shape
from shapely.ops import linemerge, nearest_points, polygonize
from shapely.strtree import STRtree

STATE_LAYER = "https://services3.arcgis.com/dBSpWiMm4bd648G0/arcgis/rest/services/Voting_Districts/FeatureServer/0"
STATE_REPORT = "https://www.pa.gov/content/dam/copapwp-pagov/en/vote/elections/pados_enrsupplementalboard_2026general.pdf"
CHECKED = "2026-12-01"
MUNICIPAL_LAYER = "https://mapservices.pasda.psu.edu/server/rest/services/pasda/PennDOT/MapServer/10"
REGISTRATION_SOURCE = "https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/voting-and-election-statistics/vrstat2026_g-9098-_20261110.txt"
COUNTIES_WITH_MUNICIPAL_NAMES = {"Lackawanna", "Luzerne", "Westmoreland"}
GREENSBURG_GIS = "https://services.arcgis.com/ovPvGwAAJ4YassIM/ArcGIS/rest/services/Greensburg_Wards/FeatureServer/0"
LATROBE_GIS = "https://services.arcgis.com/ovPvGwAAJ4YassIM/ArcGIS/rest/services/Latrobe_Wards/FeatureServer/0"
SCRANTON_GIS = "https://services7.arcgis.com/c8axx5qqzVWAC8iN/arcgis/rest/services/Scranton_City_Voting_District/FeatureServer/0"
MUNICIPAL_CLASS = {"BORO": "6", "CITY": "2", "TOWN": "5", "1TWP": "4", "2TWP": "4"}

# November registration and polling records both identify a single whole
# municipality in these cases. The older shape only identifies the row to replace.
WHOLE_MUNICIPAL_REFERENCE_LABELS = {
    ("Armstrong", "Manorville"): "MANORVILLE Voting District",
    ("Armstrong", "Elderton"): "ELDERTON Voting District",
    ("Fulton", "Valley-Hi"): "VALLEY-HI Voting District",
    ("Indiana", "Glen Campbell"): "GLEN CAMPBELL Voting District",
    ("Indiana", "Armagh"): "ARMAGH Voting District",
    ("Jefferson", "Washington"): "WASHINGTON DISTRICT EAST",
    ("Jefferson", "Young"): "YOUNG DISTRICT NORTH DIVISION 01",
    ("Perry", "Landisburg"): "LANDISBURG Voting District",
    ("Venango", "Emlenton"): "EMLENTON Voting District",
}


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
            if current_labels.get(code) != muni_key:
                continue
            confirmed_label = WHOLE_MUNICIPAL_REFERENCE_LABELS.get((county, municipality.title()))
            if label == confirmed_label and agreement >= .60:
                candidates.append(index)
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
        if county in COUNTIES_WITH_MUNICIPAL_NAMES:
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


def check_partition(outlines, units, county, municipality, minimum_coverage=.99):
    city, = (item for item in units[county.upper()] if item["properties"]["MUNICIPAL1"] == municipality.upper())
    city_outline = shape(cleaned(city["geometry"]))
    union = union_all(list(outlines.values()))
    if union.intersection(city_outline).area < minimum_coverage * max(union.area, city_outline.area):
        raise ValueError(f"{municipality} precinct outlines do not align with the city boundary")
    if sum(part.area for part in outlines.values()) - union.area > .0001 * union.area:
        raise ValueError(f"{municipality} precinct outlines overlap")


def apply_city_wards(features, ward_data, units, registration, city):
    rows_by_ward = defaultdict(list)
    for row in registration[("WESTMORELAND", "2", city.upper())]:
        if row[27] != "W":
            raise ValueError(f"Expected ward subdivisions for {city}")
        rows_by_ward[int(row[28])].append(row)

    ward_names = ["First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth"]
    pieces = defaultdict(list)
    for item in ward_data["features"]:
        props = item["properties"]
        ward = props.get("WardNUMBER") or ward_names.index(props["Ward"].split()[0]) + 1
        pieces[ward].append(shape(cleaned(item["geometry"])))
    outlines = {ward: union_all(parts) for ward, parts in pieces.items()}
    if set(outlines) != set(rows_by_ward):
        raise ValueError(f"{city} wards differ between county GIS and the November file")
    check_partition(outlines, units, "Westmoreland", city)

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
                    and item["properties"]["name"].startswith(f"{city.upper()} WARD {ward:02d}"))
        old = shape(feature["geometry"])
        if old.intersection(outlines[ward]).area < .5 * max(old.area, outlines[ward].area):
            raise ValueError(f"{city} Ward {ward} differs from the prior precinct's location")
        feature["geometry"] = mapping(outlines[ward])
        feature["properties"].update(name=f"{city} Ward {ward}" + (" Precinct 1" if row[29] else ""),
                                     stateRegistrationCode=code, localMatch=True, localSource="county ward GIS")
        count += 1
    return count


def apply_scranton_districts(features, district_data, units, registration):
    rows = registration[("LACKAWANNA", "2", "SCRANTON")]
    if any(row[27] != "W" or row[29] != "D" or row[31] != "0" for row in rows):
        raise ValueError("Expected only Scranton ward and district subdivisions")
    codes = {(int(row[28]), int(row[30])): row[3] for row in rows}
    outlines = {tuple(map(int, item["properties"]["Voting_D_1"].split("-"))): shape(cleaned(item["geometry"]))
                for item in district_data["features"] if item["properties"]["Muni"] == "Scranton City"}
    if len(codes) != 48 or len(outlines) != len(district_data["features"]) or set(outlines) != set(codes):
        raise ValueError("Scranton city GIS does not match all 48 November district names")
    check_partition(outlines, units, "Lackawanna", "Scranton")

    mapped = set()
    for item in features:
        props = item["properties"]
        match = re.fullmatch(r"Scranton Ward (\d+)(?: District (\d+))?", props["name"], re.I)
        if match is None:
            continue
        key = int(match[1]), int(match[2] or 1)
        outline = outlines[key]
        older = shape(item["geometry"])
        if key in mapped or outline.intersection(older).area < .85 * max(outline.area, older.area):
            raise ValueError(f"Scranton {key} differs from its prior district location")
        mapped.add(key)
        item["geometry"] = mapping(outline)
        props.update(stateRegistrationCode=codes[key], localMatch=True, localSource="city election GIS")
    if mapped != set(codes):
        raise ValueError("Every current Scranton precinct must replace one prior precinct")
    return len(mapped)


def apply_monessen_districts(features, city_map, units, registration):
    rows = registration[("WESTMORELAND", "2", "MONESSEN")]
    if any(row[27] != "W" or row[29] != "P" or row[31] != "0" for row in rows):
        raise ValueError("Expected only Monessen ward and precinct subdivisions")
    codes = {(int(row[28]), int(row[30])): row[3] for row in rows}
    outlines = {(item["properties"]["ward"], item["properties"]["precinct"]): shape(cleaned(item["geometry"]))
                for item in city_map["features"]}
    if len(codes) != 13 or len(outlines) != len(city_map["features"]) or set(outlines) != set(codes):
        raise ValueError("Monessen city map does not match all 13 November precinct labels")
    # The 2023 precinct map and July 2026 municipal GIS use different river boundaries.
    check_partition(outlines, units, "Westmoreland", "Monessen", minimum_coverage=.985)
    for (ward, precinct), outline in outlines.items():
        name = f"MONESSEN WARD {ward:02d} PRECINCT {precinct:02d}"
        feature, = (item for item in features if item["properties"]["name"] == name)
        old = shape(feature["geometry"])
        if outline.intersection(old).area < .5 * max(outline.area, old.area):
            raise ValueError(f"Monessen {ward}-{precinct} differs from its prior precinct location")
        feature["geometry"] = mapping(outline)
        feature["properties"].update(stateRegistrationCode=codes[ward, precinct], localMatch=True,
                                     localSource="2023 city precinct map")
    return len(outlines)


def extend_to_borough_boundary(coordinate, boundary):
    point = Point(coordinate)
    edge = nearest_points(point, boundary)[1]
    if point.distance(edge) > .0005:
        raise ValueError("Gettysburg street ends too far from the borough boundary")
    return tuple(start + 1.2 * (end - start) for start, end in zip(coordinate, edge.coords[0]))


def apply_gettysburg_wards(features, roads, units, registration, districts):
    rows = registration[("ADAMS", "6", "GETTYSBURG")]
    wards = {int(row[28]): row[3] for row in rows if row[27] == "W" and row[29:32] == ["", "", "0"]}
    polling = dict(districts)
    if set(wards) != {1, 2, 3} or any(name_key(polling.get(code, "")) != f"GETTYSBURGW{ward}"
                                       for ward, code in wards.items()):
        raise ValueError("Gettysburg wards differ from the November registration or polling records")
    borough, = (item for item in units["ADAMS"] if item["properties"]["MUNICIPAL1"] == "GETTYSBURG")
    outline = shape(cleaned(borough["geometry"]))
    lines = {item["properties"]["Abr_Anno"]: linemerge(shape(item["geometry"])) for item in roads["features"]}
    north = list(lines["CARLISLE ST"].coords)
    south = list(lines["BALTIMORE ST"].coords)
    west = list(lines["W MIDDLE ST"].coords)
    if Point(north[0]).distance(Point(south[0])) > .0005:
        raise ValueError("Gettysburg's north and south centerlines no longer meet at the town square")
    # Reconnect the north and south street centerlines across Lincoln Square.
    north_south = [extend_to_borough_boundary(south[-1], outline.boundary), *reversed(south),
                   *north, extend_to_borough_boundary(north[-1], outline.boundary)]
    west.append(extend_to_borough_boundary(west[-1], outline.boundary))
    pieces = [piece for piece in polygonize(union_all([outline.boundary, LineString(north_south), LineString(west)]))
              if outline.covers(piece.representative_point())]
    if len(pieces) != 3:
        raise ValueError("Expected three parts from Gettysburg's official street boundaries")
    # The borough defines Ward 1 as east, Ward 2 as northwest and Ward 3 as southwest.
    east = max(pieces, key=lambda piece: piece.representative_point().x)
    northwest, southwest = sorted((piece for piece in pieces if piece != east),
                                 key=lambda piece: piece.representative_point().y, reverse=True)
    outlines = {1: east, 2: northwest, 3: southwest}
    check_partition(outlines, units, "Adams", "Gettysburg", minimum_coverage=.999)
    for ward, code in wards.items():
        feature, = (item for item in features if item["properties"]["id"] == "42001" + code.zfill(6))
        old = shape(feature["geometry"])
        piece = outlines[ward]
        if old.intersection(piece).area < .95 * max(old.area, piece.area):
            raise ValueError(f"Gettysburg Ward {ward} differs from the prior precinct location")
        feature["geometry"] = cleaned(mapping(piece))
        feature["properties"].update(name=f"Gettysburg Ward {ward}", stateRegistrationCode=code,
                                     localMatch=True, localSource="borough ward map and county street GIS")
    return len(outlines)


def apply_conewago_districts(features, county_map, units, registration, districts):
    rows = registration[("ADAMS", "4", "CONEWAGO")]
    codes = {int(row[28]): row[3] for row in rows if row[27] == "X" and row[29:32] == ["", "", "0"]}
    outlines = {item["properties"]["district"]: shape(cleaned(item["geometry"]))
                for item in county_map["features"]}
    polling = dict(districts)
    if set(codes) != {1, 2, 3} or set(outlines) != codes.keys() or any(
        name_key(polling.get(code, "")) != f"CONEWAGOX{district}" for district, code in codes.items()
    ):
        raise ValueError("Conewago precincts differ between the map and November records")
    check_partition(outlines, units, "Adams", "Conewago")
    former = [item for item in features if item["properties"]["name"].startswith("CONEWAGO DISTRICT ")]
    if {item["properties"]["id"] for item in former} != {"42001000090", "42001000100"}:
        raise ValueError("Expected two former Conewago precincts")
    features[:] = [item for item in features if item not in former]
    for district, code in codes.items():
        features.append({
            "type": "Feature",
            "properties": {"id": "42001" + code.zfill(6), "name": f"Conewago District {district}",
                           "stateRegistrationCode": code, "localMatch": True, "localSource": "county election map"},
            "geometry": mapping(outlines[district]),
        })
    return len(outlines)


def build(source, report, output, registration_path=None, penn_township_path=None, greensburg_path=None, latrobe_path=None,
          scranton_path=None, monessen_path=None, gettysburg_path=None, conewago_path=None):
    directory = json.loads((output / "november-2026.json").read_text())["counties"]
    counties = sorted(directory)
    counts = precinct_counts(report)
    if any((penn_township_path, greensburg_path, latrobe_path, scranton_path, monessen_path, gettysburg_path, conewago_path)) and not registration_path:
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
        if county == "Westmoreland":
            city_sources = []
            for city, path, url in (("Greensburg", greensburg_path, GREENSBURG_GIS),
                                    ("Latrobe", latrobe_path, LATROBE_GIS)):
                if path:
                    count = apply_city_wards(features, json.loads(path.read_text()), units, registration, city)
                    local_count += count
                    city_sources.append({"name": f"{city} ward GIS", "url": url})
            if monessen_path:
                monessen = json.loads(monessen_path.read_text())
                local_count += apply_monessen_districts(features, monessen, units, registration)
                city_sources.append({"name": "Monessen precinct map (PDF)", "url": monessen["source"]})
            if city_sources:
                layer["localLinks"] = city_sources
                layer["note"] = "Solid green outlines match November precinct records to county ward GIS and published local boundary maps for Penn Township and Monessen. Solid blue outlines use July 2026 PennDOT boundaries for whole-municipality precincts. Dashed outlines use older state GIS."
        if county == "Lackawanna" and scranton_path:
            local_count = apply_scranton_districts(features, json.loads(scranton_path.read_text()), units, registration)
            layer["localLinks"] = [
                {"name": "Scranton election district GIS", "url": SCRANTON_GIS},
                {"name": "South Abington court maps and order (PDF)", "url": "lackawanna-south-abington-court-excerpts.pdf"},
                {"name": "Lackawanna public court index, case 2004-04650", "url": "https://www.lpa-homes.org/"},
            ]
            layer["note"] = "Solid green outlines show the 48 Scranton districts verified against November 2026 registration. Solid blue outlines use July 2026 PennDOT municipal boundaries. Dashed outlines use older state GIS. The South Abington court exhibits document districts 1-1, 1-2, 3-1 and 3-2. Parts of those mapped lines differ from the state outlines, which remain dashed."
        if county == "Adams" and gettysburg_path:
            roads = json.loads(gettysburg_path.read_text())
            local_count = apply_gettysburg_wards(features, roads, units, registration, directory[county]["districts"])
            layer["localLinks"] = [
                {"name": "Gettysburg ward definitions and official map",
                 "url": "https://www.gettysburgpa.gov/201/Wards-and-Ward-Maps"},
                {"name": "Adams County street centerlines",
                 "url": "https://mapservices.pasda.psu.edu/server/rest/services/pasda/AdamsCounty/MapServer/0"},
            ]
            layer["note"] = "Gettysburg’s three ward outlines trace the borough’s published street boundaries using county street centerlines and the PennDOT borough outline."
        if county == "Adams" and conewago_path:
            county_map = json.loads(conewago_path.read_text())
            local_count += apply_conewago_districts(features, county_map, units, registration, directory[county]["districts"])
            layer.setdefault("localLinks", []).append({
                "name": "Conewago Township election district map (PDF)",
                "url": "https://conewagotwp.us/wp-content/uploads/2025/03/ElectionDistricts-ConewagoTwp.pdf",
            })
            layer["note"] = (layer.get("note", "") + " Conewago's three district outlines come from the "
                             "county’s published 2025 map and match the November 2026 records.").strip()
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
    parser.add_argument("--latrobe-wards", type=Path, help="GeoJSON for the county’s Latrobe ward layer")
    parser.add_argument("--scranton-districts", type=Path, help="GeoJSON for the City of Scranton election districts")
    parser.add_argument("--monessen-districts", type=Path, help="Precincts extracted from the official Monessen map")
    parser.add_argument("--gettysburg-roads", type=Path, help="Dissolved Adams County street centerlines for Gettysburg")
    parser.add_argument("--conewago-districts", type=Path, help="Precincts extracted from the county Conewago map")
    args = parser.parse_args()
    build(args.source, args.report.read_text(), args.output, args.registration, args.penn_township,
          args.greensburg_wards, args.latrobe_wards, args.scranton_districts, args.monessen_districts,
          args.gettysburg_roads, args.conewago_districts)
