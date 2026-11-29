#!/usr/bin/env python3
"""Build the Pennsylvania church directory from OpenStreetMap.

Queries Overpass once per county (cached in tools/.cache), keeps places of
worship, assigns each to a county and municipality using the PennDOT
municipal boundaries already in war_map/, and writes one JSON file per county
plus an index. Also fits an affine longitude/latitude -> county-map.svg
transform so the directory can draw pins on the existing state map.

Source data: © OpenStreetMap contributors, ODbL 1.0.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "church-map" / "data"
CACHE = Path(__file__).resolve().parent / ".cache"
COUNTIES_GEOJSON = ROOT / "war_map" / "counties.geojson"
MUNICIPALITIES = ROOT / "war_map" / "municipalities"
PLACE_INDEX = ROOT / "war_map" / "place-index.json"
COUNTY_SVG = ROOT / "county-map.svg"

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

QUERY = (
    "[out:json][timeout:90];("
    'node["amenity"="place_of_worship"]({bbox});'
    'way["amenity"="place_of_worship"]({bbox});'
    'relation["amenity"="place_of_worship"]({bbox});'
    ");out center tags;"
)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def ring_area_centroid(ring):
    """Signed area and centroid of a lon/lat ring."""
    area = cx = cy = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][:2]
        x2, y2 = ring[(i + 1) % n][:2]
        cross = x1 * y2 - x2 * y1
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    area *= 0.5
    if abs(area) < 1e-15:
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        return 0.0, sum(xs) / n, sum(ys) / n
    return area, cx / (6 * area), cy / (6 * area)


def geometry_centroid(geometry):
    """Area-weighted centroid of a Polygon or MultiPolygon (largest parts)."""
    polys = (
        [geometry["coordinates"]]
        if geometry["type"] == "Polygon"
        else geometry["coordinates"]
    )
    total = 0.0
    sx = sy = 0.0
    for poly in polys:
        a, x, y = ring_area_centroid(poly[0])
        total += abs(a)
        sx += abs(a) * x
        sy += abs(a) * y
    if total == 0:
        return None
    return sx / total, sy / total


def point_in_ring(lon, lat, ring):
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y1 > lat) != (y2 > lat):
            xint = (x2 - x1) * (lat - y1) / (y2 - y1) + x1
            if lon < xint:
                inside = not inside
    return inside


def point_in_geometry(lon, lat, geometry):
    polys = (
        [geometry["coordinates"]]
        if geometry["type"] == "Polygon"
        else geometry["coordinates"]
    )
    for poly in polys:
        if point_in_ring(lon, lat, poly[0]) and not any(
            point_in_ring(lon, lat, hole) for hole in poly[1:]
        ):
            return True
    return False


def load_polygons(path):
    data = json.loads(path.read_text())
    out = []
    for feature in data["features"]:
        props = feature.get("properties", {})
        name = props.get("name") or props.get("county")
        if name:
            out.append((name, feature["geometry"]))
    return out


def fetch_county(name, bbox, session_state):
    cache_file = CACHE / f"{slug(name)}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text())
    south, west, north, east = bbox
    query = QUERY.format(bbox=f"{south},{west},{north},{east}")
    last_error = None
    for attempt in range(12):
        endpoint = ENDPOINTS[attempt % len(ENDPOINTS)]
        command = [
            "curl", "-sS", "--fail", "-m", "150",
            "-H", "Accept: application/json",
            "-A", "YRPAP-ChurchDirectory/1.0 (static site build)",
            "--data-urlencode", f"data={query}",
            endpoint,
        ]
        try:
            result = subprocess.run(command, capture_output=True, check=False)
            if result.returncode != 0:
                raise RuntimeError(result.stderr.decode().strip() or f"curl exit {result.returncode}")
            payload = json.loads(result.stdout.decode())
            CACHE.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(payload))
            return payload
        except (RuntimeError, json.JSONDecodeError) as exc:
            last_error = exc
            wait = 5 * (attempt + 1)
            print(f"  retry {name} in {wait}s ({exc})", flush=True)
            time.sleep(wait)
    raise SystemExit(f"Overpass failed for {name}: {last_error}")


WEBSITE_TAGS = ("website", "contact:website", "url", "website:en")


def clean_website(value):
    if not value:
        return None
    value = value.strip()
    if not value or " " in value:
        return None
    if value.startswith(("http://", "https://")):
        return value
    if "." in value and not value.startswith(("mailto:", "tel:")):
        return "https://" + value
    return None


def clean_text(value):
    if not value:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def titleize(value):
    if not value:
        return None
    return clean_text(value.replace("_", " ")).title()


CHURCH_NAME = re.compile(
    r"\b(church|chapel|cathedral|basilica|parish|convent|tabernacle|"
    r"baptist|catholic|presbyterian|methodist|lutheran|episcopal|"
    r"adventist|pentecostal|orthodox|kingdom hall)\b",
    re.IGNORECASE,
)


def is_church(religion, name, denomination):
    """Exclude explicitly non-Christian worship sites and ambiguous untagged sites."""
    if religion:
        return religion.strip().lower() == "christian"
    return bool(CHURCH_NAME.search(" ".join((name or "", denomination or ""))))


def record_from_element(element, county_name, municipalities):
    tags = element.get("tags") or {}
    lon = lat = None
    if element["type"] == "node":
        lon, lat = element.get("lon"), element.get("lat")
    else:
        center = element.get("center") or {}
        lon, lat = center.get("lon"), center.get("lat")
    if lon is None or lat is None:
        return None

    name = (
        tags.get("name")
        or tags.get("name:en")
        or tags.get("official_name")
        or tags.get("operator")
    )
    if not is_church(tags.get("religion"), name, tags.get("denomination")):
        return None
    website = None
    for tag in WEBSITE_TAGS:
        website = clean_website(tags.get(tag))
        if website:
            break
    if not name and not website:
        return None

    street = " ".join(
        part
        for part in (tags.get("addr:housenumber"), tags.get("addr:street"))
        if part
    ) or None
    municipality = "Unassigned"
    for mun_name, geometry in municipalities:
        if point_in_geometry(lon, lat, geometry):
            municipality = mun_name
            break

    return {
        "id": f"osm-{element['type'][0]}{element['id']}",
        "name": clean_text(name) or "Unnamed place of worship",
        "municipality": municipality,
        "county": county_name,
        "religion": titleize(tags.get("religion")),
        "denomination": titleize(tags.get("denomination")),
        "street": clean_text(street),
        "city": clean_text(tags.get("addr:city")),
        "zip": clean_text(tags.get("addr:postcode")),
        "phone": clean_text(tags.get("phone") or tags.get("contact:phone")),
        "website": website,
        "serviceTimes": clean_text(
            tags.get("service_times") or tags.get("service:times")
        ),
        "description": clean_text(tags.get("description")),
        "operator": clean_text(tags.get("operator")),
        "lat": round(lat, 5),
        "lon": round(lon, 5),
        "osm": f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
    }


def dedupe_key(record):
    name = re.sub(r"[^a-z0-9]+", "", (record["name"] or "").lower())
    return (name, round(record["lat"], 3), round(record["lon"], 3))


def svg_path_centroid(path_d):
    """Area centroid of one SVG county path in viewBox coordinates."""
    tokens = re.findall(r"[MZ]|-?\d+(?:\.\d+)?", path_d)
    subpath = []
    parts = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token == "M":
            if subpath:
                parts.append(subpath)
            subpath = []
            i += 1
        elif token == "Z":
            if subpath:
                parts.append(subpath)
                subpath = []
            i += 1
        else:
            x = float(tokens[i])
            y = float(tokens[i + 1])
            subpath.append((x, y))
            i += 2
    if subpath:
        parts.append(subpath)
    total = sx = sy = 0.0
    for ring in parts:
        if len(ring) < 3:
            continue
        a, x, y = ring_area_centroid(ring)
        total += abs(a)
        sx += abs(a) * x
        sy += abs(a) * y
    if total == 0:
        return None
    return sx / total, sy / total


def fit_transform(samples):
    """Least-squares affine fit lon/lat -> x/y."""
    a = []
    for lon, lat, _x, _y in samples:
        a.append([lon, lat, 1.0])
    a = __import__("numpy").array(a)
    xs = __import__("numpy").array([s[2] for s in samples])
    ys = __import__("numpy").array([s[3] for s in samples])
    cx, *_ = __import__("numpy").linalg.lstsq(a, xs, rcond=None)
    cy, *_ = __import__("numpy").linalg.lstsq(a, ys, rcond=None)
    return cx.tolist(), cy.tolist()


def load_pbf_elements(path):
    """Extract places of worship from an OpenStreetMap .osm.pbf extract."""
    import osmium

    elements = []

    class Handler(osmium.SimpleHandler):
        def node(self, node):
            tags = node.tags
            if tags.get("amenity") != "place_of_worship":
                return
            location = node.location
            elements.append(
                {
                    "type": "node",
                    "id": node.id,
                    "lat": location.lat,
                    "lon": location.lon,
                    "tags": dict(tags),
                }
            )

        def way(self, way):
            tags = way.tags
            if tags.get("amenity") != "place_of_worship":
                return
            points = []
            for node in way.nodes:
                location = node.location
                if location.valid():
                    points.append((location.lon, location.lat))
            if not points:
                return
            elements.append(
                {
                    "type": "way",
                    "id": way.id,
                    "center": {
                        "lon": sum(p[0] for p in points) / len(points),
                        "lat": sum(p[1] for p in points) / len(points),
                    },
                    "tags": dict(tags),
                }
            )

    Handler().apply_file(str(path), locations=True)
    return elements


def main():
    parser = argparse.ArgumentParser(description="Build the Pennsylvania church directory")
    parser.add_argument(
        "--pbf",
        type=Path,
        help="Read an OpenStreetMap .osm.pbf extract instead of querying Overpass",
    )
    args = parser.parse_args()

    pbf_elements = load_pbf_elements(args.pbf) if args.pbf else None
    if pbf_elements is not None:
        print(f"Loaded {len(pbf_elements)} places of worship from {args.pbf}", flush=True)

    county_features = json.loads(COUNTIES_GEOJSON.read_text())["features"]
    counties = [
        (f["properties"]["county"], f["geometry"]) for f in county_features
    ]
    municipality_cache = {}
    place_index = json.loads(PLACE_INDEX.read_text())

    records_by_county = {}
    seen = set()
    for county_name, geometry in counties:
        coords = []

        def collect(g):
            if g["type"] == "Polygon":
                for ring in g["coordinates"]:
                    coords.extend(ring)
            else:
                for poly in g["coordinates"]:
                    for ring in poly:
                        coords.extend(ring)

        collect(geometry)
        south = min(p[1] for p in coords) - 0.02
        west = min(p[0] for p in coords) - 0.02
        north = max(p[1] for p in coords) + 0.02
        east = max(p[0] for p in coords) + 0.02
        print(f"Fetching {county_name}…", flush=True)
        if pbf_elements is not None:
            payload_elements = pbf_elements
        else:
            payload = fetch_county(county_name, (south, west, north, east), None)
            payload_elements = payload.get("elements", [])
        if county_name not in municipality_cache:
            municipality_cache[county_name] = load_polygons(
                MUNICIPALITIES / f"{slug(county_name)}.geojson"
            )
        municipalities = municipality_cache[county_name]
        records = []
        for element in payload_elements:
            lon = (
                element.get("lon")
                if element["type"] == "node"
                else (element.get("center") or {}).get("lon")
            )
            lat = (
                element.get("lat")
                if element["type"] == "node"
                else (element.get("center") or {}).get("lat")
            )
            if lon is None or lat is None:
                continue
            if not point_in_geometry(lon, lat, geometry):
                continue
            key = (element["type"], element["id"])
            if key in seen:
                continue
            seen.add(key)
            record = record_from_element(element, county_name, municipalities)
            if record:
                records.append(record)

        deduped = {}
        for record in records:
            deduped.setdefault(dedupe_key(record), record)
        records = list(deduped.values())
        records.sort(
            key=lambda r: (
                r["municipality"].lower() == "unassigned",
                r["municipality"].lower(),
                r["name"].lower(),
            )
        )
        records_by_county[county_name] = records
        print(f"  {len(records)} places", flush=True)
        time.sleep(2)

    # County/municipality index, including townships with no result yet.
    index_counties = []
    for county_name, geometry in counties:
        counts = {}
        for record in records_by_county[county_name]:
            counts[record["municipality"]] = counts.get(record["municipality"], 0) + 1
        listed = place_index.get(county_name, {}).get("places", [])
        municipalities = [
            {"name": name, "count": counts.get(name, 0)} for name in listed
        ]
        extra = sorted(set(counts) - set(listed))
        municipalities.extend({"name": name, "count": counts[name]} for name in extra)
        index_counties.append(
            {
                "name": county_name,
                "slug": slug(county_name),
                "count": len(records_by_county[county_name]),
                "municipalities": municipalities,
            }
        )

    # Fit the projection used by county-map.svg from area centroids.
    svg = COUNTY_SVG.read_text()
    path_centroids = {}
    for match in re.finditer(
        r'<path data-county="([^"]+)"[^>]*d="([^"]+)"', svg
    ):
        centroid = svg_path_centroid(match.group(2))
        if centroid:
            path_centroids[match.group(1)] = centroid
    samples = []
    for county_name, geometry in counties:
        if county_name not in path_centroids:
            continue
        centroid = geometry_centroid(geometry)
        if not centroid:
            continue
        x, y = path_centroids[county_name]
        samples.append((centroid[0], centroid[1], x, y))
    # Drop the worst outliers once, then refit.
    cx = cy = None
    for _ in range(2):
        cx, cy = fit_transform(samples)
        errors = []
        for lon, lat, x, y in samples:
            px = cx[0] * lon + cx[1] * lat + cx[2]
            py = cy[0] * lon + cy[1] * lat + cy[2]
            errors.append((math.hypot(px - x, py - y), (lon, lat, x, y)))
        errors.sort(reverse=True)
        print(
            "Projection error px: max {:.1f}, median {:.1f}".format(
                errors[0][0], errors[len(errors) // 2][0]
            ),
            flush=True,
        )
        samples = [item for _, item in errors[:-3]]

    for county_name, records in records_by_county.items():
        for record in records:
            if cx and cy:
                record["x"] = round(
                    cx[0] * record["lon"] + cx[1] * record["lat"] + cx[2], 1
                )
                record["y"] = round(
                    cy[0] * record["lon"] + cy[1] * record["lat"] + cy[2], 1
                )

    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    with_site = 0
    zip_counts = {}
    for county_name, records in records_by_county.items():
        total += len(records)
        with_site += sum(1 for record in records if record["website"])
        for record in records:
            zip_code = (record.get("zip") or "").strip()
            if re.fullmatch(r"\d{5}", zip_code):
                key = (zip_code, county_name, record["municipality"])
                zip_counts[key] = zip_counts.get(key, 0) + 1
        (OUT / f"{slug(county_name)}.json").write_text(
            json.dumps(records, ensure_ascii=False, separators=(",", ":"))
        )
    zips = {}
    for (zip_code, county_name, municipality), count in sorted(
        zip_counts.items(), key=lambda item: item[1], reverse=True
    ):
        zips.setdefault(zip_code, [county_name, municipality])
    index = {
        "generated": time.strftime("%Y-%m-%d"),
        "source": "OpenStreetMap contributors, ODbL 1.0",
        "sourceUrl": "https://www.openstreetmap.org/copyright",
        "total": total,
        "totalWithWebsite": with_site,
        "projection": {"x": cx, "y": cy},
        "zips": zips,
        "counties": index_counties,
    }
    (OUT / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    )
    print(f"Wrote {total} places across {len(records_by_county)} counties")


if __name__ == "__main__":
    main()
