"""Extract Monessen election districts from the city's published geospatial PDF."""
import argparse
import json
import re
from pathlib import Path

import pymupdf
from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import Point, Polygon, mapping

SOURCE = "https://www.cityofmonessen.com/wp-content/uploads/2023/05/Voter-Map.pdf"


def georeference(document, page):
    viewport = document.xref_get_key(page.xref, "VP")[1]
    left, top, right, bottom = map(float, re.search(r"/BBox\[(.*?)\]", viewport)[1].split())
    measure = document.xref_object(int(re.search(r"/Measure\s+(\d+)\s+0\s+R", viewport)[1]))
    locations = [float(value) for value in re.search(r"/LPTS\s*\[(.*?)\]", measure, re.S)[1].split()]
    if locations != [0, 1, 0, 0, 1, 0, 1, 1]:
        raise ValueError("Unexpected corner order in Monessen map")
    projection = document.xref_object(int(re.search(r"/GCS\s+(\d+)\s+0\s+R", measure)[1]))
    if "StatePlane_Pennsylvania_South_FIPS_3702_Feet" not in projection:
        raise ValueError("Expected Pennsylvania South State Plane in US survey feet")

    geographic = Transformer.from_crs(2272, 4326, always_xy=True)
    projected = Transformer.from_crs(4326, 2272, always_xy=True)
    coordinates = [float(value) for value in re.search(r"/GPTS\s*\[(.*?)\]", measure, re.S)[1].split()]
    sw, nw, ne, se = [projected.transform(lon, lat) for lat, lon in zip(coordinates[::2], coordinates[1::2])]
    if max(abs(sw[0] - nw[0]), abs(se[0] - ne[0]), abs(sw[1] - se[1]), abs(nw[1] - ne[1])) > 25:
        raise ValueError("Expected a rectangular State Plane extent")
    west, east = (sw[0] + nw[0]) / 2, (se[0] + ne[0]) / 2
    south, north = (sw[1] + se[1]) / 2, (nw[1] + ne[1]) / 2

    def convert(point):
        fraction_x = (point.x - left) / (right - left)
        fraction_y = (point.y - (page.rect.height - top)) / (top - bottom)
        return geographic.transform(west + fraction_x * (east - west), north - fraction_y * (north - south))

    return convert


def label_points(page, convert):
    points = {}
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            label = re.fullmatch(r"MONESSEN (\d)-(\d)", "".join(span["text"] for span in line["spans"]))
            if label:
                left, top, right, bottom = line["bbox"]
                point = pymupdf.Point((left + right) / 2, (top + bottom) / 2)
                points[int(label[1]), int(label[2])] = Point(convert(point))
    return points


def extract(pdf):
    with pymupdf.open(pdf) as document:
        page = document[0]
        convert = georeference(document, page)
        labels = label_points(page, convert)
        features = []
        for item in page.get_drawings():
            if item.get("layer") != "Monessen_Voter_Districts":
                continue
            lines = item["items"]
            if any(line[0] != "l" for line in lines) or any(a[2] != b[1] for a, b in zip(lines, lines[1:])):
                raise ValueError("Expected a continuous vector path for every Monessen district")
            polygon = make_valid(Polygon([convert(line[1]) for line in lines] + [convert(lines[-1][2])]))
            (ward, precinct), = (key for key, point in labels.items() if polygon.covers(point))
            features.append({
                "type": "Feature",
                "properties": {"ward": ward, "precinct": precinct},
                "geometry": mapping(polygon),
            })
        if len(features) != 13 or len(labels) != 13:
            raise ValueError("Expected 13 precincts in the Monessen map")
        return {"type": "FeatureCollection", "source": SOURCE, "features": features}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(extract(args.pdf), separators=(",", ":")) + "\n")
