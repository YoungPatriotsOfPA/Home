"""Build Pennsylvania precinct layers from county November 2026 results maps.

Inputs are the public Clarity geometry JSON, its precinct status JSON, and the
site precinct directory with the previously generated state reference layer.
Requires Shapely 2.
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from shapely import make_valid, union_all
from shapely.geometry import Polygon, mapping, shape
from shapely.strtree import STRtree

WESTMORELAND_RESULTS = "https://results.enr.clarityelections.com/PA/Westmoreland/127568/web.345435/#/reporting"
WESTMORELAND_CERTIFIED = "https://www.westmorelandcountypa.gov/DocumentCenter/View/36609/Official-Precinct-Detail-2026-General"
WESTMORELAND_GEOMETRY = "https://results.enr.clarityelections.com/PA/Westmoreland/127568/387422/json/05a4c749-ef40-4592-98ff-0998799b31b3.json"
LUZERNE_RESULTS = "https://results.enr.clarityelections.com/PA/Luzerne/127566/web.345435/#/reporting"
LUZERNE_GEOMETRY = "https://results.enr.clarityelections.com/PA/Luzerne/127566/386604/json/c4399dc8-f4de-4de7-8765-a450bbd275a8.json"
REGISTRATION = "https://www.pa.gov/content/dam/copapwp-pagov/en/dos/resources/voting-and-elections/voting-and-election-statistics/vrstat2026_g-9098-_20261110.txt"
ENCLAVES = {
    "DONEGAL TOWNSHIP FOUR MILE RUN": "DONEGAL BORO",
    "HEMPFIELD TOWNSHIP EAST ADAMSBURG": "ADAMSBURG BORO",
    "HEMPFIELD TOWNSHIP #5 WENDEL-HERMINIE": "ARONA BORO",
    "LIGONIER TOWNSHIP LAUGHLINTOWN": "LAUREL MOUNTAIN BORO",
    "ST. CLAIR TOWNSHIP SEWARD": "SEWARD BORO",
}
CODE_GROUPS = {
    "820": ["820", "825"],
    "1245": ["1240"],
    "1682": ["1680"],
    "1684": ["1685"],
    "1692": ["1690"],
    "1694": ["1695"],
    "2851": ["2850", "2855"],
}
SPELLINGS = {
    "HECLA": "HECCLA", "LAUGHLINTOWN": "LAUGHLINSTOWN",
    "WENDELHERMINIE": "WENDELHERM", "LINCOLNHEIGHTSEAST": "LINCOLNHEIGHTS",
    "WESTMORELANDHOMESTEADS": "WESTMORELAND", "OAKLANDCROSSROADS": "OAKLANDROADS",
}


def decode_polyline(encoded):
    """Decode a Google polyline to longitude/latitude pairs."""
    deltas = []
    value = shift = 0
    for char in encoded:
        digit = ord(char) - 63
        value |= (digit & 31) << shift
        if digit & 32:
            shift += 5
            continue
        deltas.append(~(value >> 1) if value & 1 else value >> 1)
        value = shift = 0
    if shift or len(deltas) % 2:
        raise ValueError("Invalid encoded coordinate sequence")
    latitude = longitude = 0
    points = []
    for lat_delta, lon_delta in zip(deltas[::2], deltas[1::2]):
        latitude += lat_delta
        longitude += lon_delta
        points.append((longitude / 100000, latitude / 100000))
    return points


def polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygon_parts(part)


def county_outlines(rows, reported_names, count, enclaves):
    grouped = defaultdict(list)
    for row in rows:
        polygon = make_valid(Polygon(decode_polyline(row["GCords"])))
        grouped[row["Name"]].extend(polygon_parts(polygon))
    if len(reported_names) != count or set(grouped) != set(reported_names):
        raise ValueError("County geometry and official election precinct names differ")
    outlines = {name: union_all(parts) for name, parts in grouped.items()}
    # The display map draws these boroughs atop their surrounding townships.
    for township, borough in enclaves.items():
        if not outlines[township].covers(outlines[borough]):
            raise ValueError(f"{borough} no longer fits inside {township}")
        outlines[township] = outlines[township].difference(outlines[borough])
    if any(outline.is_empty or not outline.is_valid for outline in outlines.values()):
        raise ValueError("Invalid county precinct polygon")
    if sum(outline.area for outline in outlines.values()) > union_all(list(outlines.values())).area * 1.0003:
        raise ValueError("County precinct outlines overlap beyond rounding tolerance")
    return outlines


def name_key(name):
    return re.sub(r"[^A-Z0-9]+", "", name.upper().replace("MT.", "MOUNT"))


def equivalent_names(county_name, registration_name):
    county_name = re.sub(r"^(ALLEGHENY TOWNSHIP #\d+) .*", r"\1", county_name)
    county_name = re.sub(r"^(HEMPFIELD TOWNSHIP) #\d+ ", r"\1 ", county_name)
    county_name = re.sub(r"\b(\d+)(?:ST|ND|RD|TH)\b", r"\1", county_name)
    county_name = re.sub(r"\b(?:BORO|TOWNSHIP|WARD|DISTRICT|NO)\b", "", county_name)
    registration_name = re.sub(r"\(.*\)|\b[WPDX]\b", "", registration_name, flags=re.I)
    county_key = name_key(county_name)
    for alias, canonical in SPELLINGS.items():
        county_key = county_key.replace(alias, canonical)
    registration_key = name_key(registration_name)
    return county_key == registration_key


def westmoreland(rows, status, directory, reference):
    precincts = dict(directory["counties"]["Westmoreland"]["districts"])
    outlines = county_outlines(rows, status["P"], 306, ENCLAVES)
    ref = [(item["properties"]["id"][5:].lstrip("0"), shape(item["geometry"]))
           for item in reference["features"]]
    shapes = [outline for _, outline in ref]
    tree = STRtree(shapes)
    ref_by_code = dict(ref)
    features = []
    used_codes = set()
    mismatches = []
    for name, outline in outlines.items():
        # The older GIS provides a spatial crosscheck for the November names,
        # not the final outline. Pleasant Unity is a single county precinct.
        if name == "UNITY TOWNSHIP PLEASANT UNITY":
            code = "2851"
            prior = union_all([ref_by_code["2851"], ref_by_code["2852"]])
        else:
            candidates = tree.query(outline, predicate="intersects")
            index = max(candidates, key=lambda idx: outline.intersection(shapes[idx]).area)
            code, prior = ref[index]
        if outline.intersection(prior).area < .5 * max(outline.area, prior.area):
            raise ValueError(f"Boundary is out of position for {name}")
        codes = CODE_GROUPS.get(code, [code])
        if not equivalent_names(name, precincts[codes[0]]):
            mismatches.append((code, name, precincts[codes[0]]))
        if used_codes.intersection(codes):
            raise ValueError(f"Duplicate precinct registration code for {name}")
        used_codes.update(codes)
        features.append(precinct(name.title(), outline, codes))
    if used_codes != precincts.keys():
        raise ValueError("County outlines did not match every November registration record")
    if mismatches:
        raise ValueError(f"Check county and registration names: {mismatches}")
    return layer(
        features, [WESTMORELAND_RESULTS, WESTMORELAND_CERTIFIED, WESTMORELAND_GEOMETRY],
        "The county’s official November 2026 results map shows all 306 precincts. Hempfield Middletown and Pleasant Unity each combine two congressional registration records into one precinct outline.",
        [
            {"name": "County map geometry", "url": WESTMORELAND_GEOMETRY},
            {"name": "Monessen precinct map (PDF)", "url": "https://www.cityofmonessen.com/wp-content/uploads/2023/05/Voter-Map.pdf"},
        ],
    )


def luzerne(rows, status, registration_path):
    outlines = county_outlines(rows, status["P"], 186, {})
    kinds = {"2": "CITY", "4": "TOWNSHIP", "6": "BORO"}
    registration = defaultdict(list)
    with registration_path.open() as stream:
        for row in csv.reader(stream):
            if row[2] == "40":
                number = row[28].split(" (", 1)[0].lstrip("0")
                registration[name_key(row[26]), kinds[row[25]], number].append(row[3])

    # The county map calls these wards 01 and 02. Their locations agree
    # with North and South in the state's precinct boundary layer.
    dallas_wards = {"1": "NORTH", "2": "SOUTH"}
    features = []
    for name, outline in outlines.items():
        parsed = re.fullmatch(r"(.+) (BORO|TOWNSHIP|CITY)(?: (?:WARD |DIST )?(\d+))?", name.upper())
        if parsed is None:
            raise ValueError(f"Unrecognized Luzerne precinct name: {name}")
        municipality, kind, number = parsed.groups()
        number = (number or "").lstrip("0")
        if municipality == "DALLAS" and kind == "BORO":
            number = dallas_wards[number]
        codes = registration.pop((name_key(municipality), kind, number))
        features.append(precinct(name, outline, codes))

    if registration or sum(len(item["properties"]["stateRegistrationCodes"]) for item in features) != 187:
        raise ValueError("Luzerne outlines did not match all November registration records")
    return layer(
        features, [LUZERNE_RESULTS, REGISTRATION, LUZERNE_GEOMETRY],
        "The county’s November 2026 results map shows all 186 precincts. Butler District 5 combines two congressional registration records into one precinct outline.",
        [{"name": "County map geometry", "url": LUZERNE_GEOMETRY}],
    )


def precinct(name, outline, codes):
    return {
        "type": "Feature", "geometry": mapping(outline),
        "properties": {"id": codes[0], "name": name, "stateRegistrationCodes": codes},
    }


def layer(features, sources, note, links):
    return {
        "type": "FeatureCollection", "coverage": "verified", "checked": "2026-12-01",
        "sources": sources, "localLinks": links, "note": note,
        "features": sorted(features, key=lambda feature: int(feature["properties"]["id"])),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("county", choices=("westmoreland", "luzerne"))
    parser.add_argument("geometry", type=Path)
    parser.add_argument("status", type=Path)
    parser.add_argument("site", type=Path)
    parser.add_argument("--registration", type=Path, help="November registration data required for Luzerne")
    args = parser.parse_args()
    rows = json.loads(args.geometry.read_text())
    status = json.loads(args.status.read_text())
    if args.county == "westmoreland":
        directory = json.loads((args.site / "november-2026.json").read_text())
        reference = json.loads((args.site / "reference" / "westmoreland.geojson").read_text())
        result = westmoreland(rows, status, directory, reference)
    else:
        if args.registration is None:
            parser.error("--registration is required for Luzerne")
        result = luzerne(rows, status, args.registration)
    destination = args.site / f"{args.county}-boundaries.geojson"
    destination.write_text(json.dumps(result, separators=(",", ":")) + "\n")
