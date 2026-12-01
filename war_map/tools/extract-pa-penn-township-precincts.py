"""Extract the eleven election districts from the township's geospatial PDF."""
import argparse
import json
import re
from math import asinh, atan, degrees, radians, sinh, tan
from pathlib import Path

import pymupdf
from shapely import make_valid, union_all
from shapely.geometry import Polygon, mapping

SOURCE = "https://penntwp.org/wp-content/uploads/2024/01/Ward-Map-and-Descriptions-for-Website.pdf"


def georeference(document, page):
    viewport = document.xref_get_key(page.xref, "VP")[1]
    left, top, right, bottom = map(float, re.search(r"/BBox\[(.*?)\]", viewport)[1].split())
    measure = document.xref_object(int(re.search(r"/Measure\s+(\d+)\s+0\s+R", viewport)[1]))
    if tuple(map(float, re.search(r"/LPTS\s*\[(.*?)\]", measure, re.S)[1].split())) != (0, 1, 0, 0, 1, 0, 1, 1):
        raise ValueError("Unexpected geospatial control points in precinct PDF")
    south, west, north, nw, ne, east, se, sw = map(float, re.search(r"/GPTS\s*\[(.*?)\]", measure, re.S)[1].split())
    if (sw, nw, se, ne) != (east, west, south, north):
        raise ValueError("Expected a north-aligned precinct map")
    south_y = asinh(tan(radians(south)))
    north_y = asinh(tan(radians(north)))

    def convert(point):
        horizontal = (point.x - left) / (right - left)
        vertical = (point.y - (page.rect.height - top)) / (top - bottom)
        latitude = degrees(atan(sinh(north_y + vertical * (south_y - north_y))))
        return west + horizontal * (east - west), latitude

    return convert


def extract(pdf):
    with pymupdf.open(pdf) as document:
        page = document[0]
        convert = georeference(document, page)
        features = []
        for item in page.get_drawings():
            label = re.fullmatch(r"PRECINCT (\d)-(\d)", item.get("layer") or "")
            if not label or "f" not in item["type"]:
                continue
            lines = item["items"]
            if any(line[0] != "l" for line in lines) or any(a[2] != b[1] for a, b in zip(lines, lines[1:])):
                raise ValueError(f"Expected one continuous vector path for {label[0]}")
            polygon = make_valid(Polygon([convert(line[1]) for line in lines] + [convert(lines[-1][2])]))
            parts = [polygon] if polygon.geom_type == "Polygon" else [g for g in polygon.geoms if g.geom_type == "Polygon"]
            features.append({
                "type": "Feature",
                "properties": {"ward": int(label[1]), "precinct": int(label[2])},
                "geometry": mapping(union_all(parts)),
            })
        return {"type": "FeatureCollection", "source": SOURCE, "features": features}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(extract(args.pdf), separators=(",", ":")) + "\n")
