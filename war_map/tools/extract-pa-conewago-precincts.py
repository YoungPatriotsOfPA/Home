"""Extract the three precinct polygons from Adams County's March 2025 GeoPDF."""
import argparse
import json
from pathlib import Path

import numpy as np
import pymupdf
from pypdf import PdfReader
from pyproj import CRS, Transformer
from shapely import make_valid, transform
from shapely.geometry import Polygon, mapping


def extract(pdf_path):
    page = PdfReader(pdf_path).pages[0]
    viewport, = page["/VP"]
    measure = viewport["/Measure"]
    crs = CRS.from_wkt(str(measure["/GCS"]["/WKT"]))
    to_state = Transformer.from_crs(4326, crs, always_xy=True)
    to_lonlat = Transformer.from_crs(crs, 4326, always_xy=True)
    left, bottom, right, top = map(float, viewport["/BBox"])
    height = float(page.mediabox.height)
    pixels = [(left + (right - left) * x, height - bottom - (top - bottom) * y, 1)
              for x, y in zip(measure["/LPTS"][::2], measure["/LPTS"][1::2])]
    coordinates = [to_state.transform(lon, lat)
                   for lat, lon in zip(measure["/GPTS"][::2], measure["/GPTS"][1::2])]
    matrix, *_ = np.linalg.lstsq(pixels, coordinates, rcond=None)
    if np.abs(np.asarray(pixels) @ matrix - coordinates).max() > 1:
        raise ValueError("GeoPDF calibration exceeds one State Plane foot")

    districts = {}
    # The county's map legend defines the green, blue, and purple precinct fills.
    color_districts = {.67063: 1, .60157: 2, .59045: 3}
    with pymupdf.open(pdf_path) as pdf:
        for drawing in pdf[0].get_drawings():
            items = drawing["items"]
            fill = drawing["fill"]
            district = color_districts.get(round(fill[0], 5)) if fill and len(items) > 100 else None
            if district is None:
                continue
            if district in districts or any(item[0] != "l" for item in items):
                raise ValueError("Expected one closed line path per precinct")
            points = [item[1] for item in items]
            if points[0] != items[-1][2] or any(
                left[2] != right[1] for left, right in zip(items, items[1:])
            ):
                raise ValueError("Precinct path does not form a closed polygon")
            polygon = Polygon(np.asarray([(x, y, 1) for x, y in points]) @ matrix)
            districts[district] = make_valid(transform(polygon, to_lonlat.transform, interleaved=False))

    if set(districts) != {1, 2, 3}:
        raise ValueError("Expected all three Conewago precincts in the map")
    return {"type": "FeatureCollection",
            "features": [{"type": "Feature", "properties": {"district": district}, "geometry": mapping(polygon)}
                         for district, polygon in sorted(districts.items())]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(extract(args.pdf), separators=(",", ":")) + "\n")
