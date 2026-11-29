"""Refresh PA school locations and scholarship organization directories.

Run from the repository root with: python3 education/data/build.py
Sources are public NCES and PA DCED records; see education/data/README.md.
"""
import html
import json
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parent
SCHOOL_LAYERS = [
    ("private", "2023-24", "https://services1.arcgis.com/Ua5sjt3LWTPigjyD/arcgis/rest/services/Private_School_Locations_Current/FeatureServer/0"),
    ("public", "2024-25", "https://nces.ed.gov/opengis/rest/services/K12_School_Locations/EDGE_GEOCODE_PUBLICSCH_2425/MapServer/0"),
]
ORG_PAGES = [
    ("EITC", "https://dced.pa.gov/scholarship-organizations/"),
    ("OSTC", "https://dced.pa.gov/opportunity-scholarship-organizations/"),
]
HEADERS = {"User-Agent": "PAEducationGuide/1.0 (YoungRepublicansOfPA/Home source refresh)"}

class TableReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.table = False
        self.row = None
        self.cell = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table" and a.get("id") in {"eitc_so_list", "ostc"}:
            self.table = True
        if self.table and tag == "tr":
            self.row = []
        if self.row is not None and tag in {"td", "th"}:
            self.cell = {"text": [], "href": ""}
        if self.cell is not None and tag == "a":
            self.cell["href"] = a.get("href", "")

    def handle_data(self, data):
        if self.cell is not None:
            self.cell["text"].append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.cell["text"] = re.sub(r"\s+", " ", html.unescape("".join(self.cell["text"]))).strip()
            self.row.append(self.cell)
            self.cell = None
        if tag == "tr" and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None
        if tag == "table" and self.table:
            self.table = False


def fetch_schools(session):
    out = []
    for kind, year, base in SCHOOL_LAYERS:
        count_response = session.get(base + "/query", params={"where": "STATE='PA'", "returnCountOnly": "true", "f": "json"}, timeout=60)
        count_response.raise_for_status()
        expected = count_response.json()["count"]
        records = []
        for offset in range(0, expected, 2000):
            params = {"where": "STATE='PA'", "outFields": "*", "returnGeometry": "false", "resultOffset": offset, "resultRecordCount": 2000, "orderByFields": "OBJECTID", "f": "json"}
            r = session.get(base + "/query", params=params, timeout=90)
            r.raise_for_status()
            payload = r.json()
            if "error" in payload:
                raise RuntimeError(payload["error"])
            records += [feature["attributes"] for feature in payload["features"]]
        if len(records) != expected:
            raise RuntimeError(f"{kind}: expected {expected}, got {len(records)}")
        for rec in records:
            try:
                lat, lon = float(rec["LAT"]), float(rec["LON"])
            except (TypeError, ValueError):
                continue
            if not (39.5 < lat < 42.6 and -81.0 < lon < -74.5):
                continue
            name = (rec.get("NAME") or "").strip()
            if not name:
                continue
            county = re.sub(r"\s+County$", "", (rec.get("NMCNTY") or "").strip(), flags=re.I)
            out.append({
                "id": str(rec.get("PPIN") or rec.get("NCESSCH") or rec["OBJECTID"]),
                "type": kind,
                "name": name,
                "street": (rec.get("STREET") or "").strip(),
                "city": (rec.get("CITY") or "").strip(),
                "zip": str(rec.get("ZIP") or "")[:5],
                "county": county,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "year": year,
            })
    return sorted(out, key=lambda x: (x["county"], x["name"]))


def clean_website(raw):
    raw = html.unescape(re.sub(r"<[^>]+>", "", raw or "")).strip()
    if not raw or raw == "#":
        return ""
    if not raw.startswith(("https://", "http://")):
        raw = "https://" + raw.removeprefix("www.")
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or "." not in parsed.netloc:
        return ""
    return raw


def fetch_orgs(session):
    merged = {}
    for program, url in ORG_PAGES:
        r = session.get(url, timeout=60)
        r.raise_for_status()
        reader = TableReader()
        reader.feed(r.text)
        headers = [c["text"].lower() for c in reader.rows[0]]
        if "county" not in headers:
            raise RuntimeError(f"Unable to parse {program} table")
        for row in reader.rows[1:]:
            values = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
            name = values.get("organization name", {}).get("text", "").strip()
            county = values.get("county", {}).get("text", "").strip()
            if not name or not county:
                continue
            website = values.get("web-site", {})
            site = clean_website(website.get("href") or website.get("text"))
            address = " ".join(values.get(f"address #{i}", {}).get("text", "") for i in (1, 2, 3)).strip()
            key = (name.casefold(), county.casefold())
            if key not in merged:
                merged[key] = {"name": name, "county": county, "address": re.sub(r"\s+", " ", address), "website": site, "programs": []}
            if site and not merged[key]["website"]:
                merged[key]["website"] = site
            merged[key]["programs"].append(program)
    return sorted(merged.values(), key=lambda x: (x["county"], x["name"]))


def main():
    session = requests.Session()
    session.headers.update(HEADERS)
    schools = fetch_schools(session)
    orgs = fetch_orgs(session)
    (ROOT / "schools.json").write_text(json.dumps({"checked": str(date.today()), "sources": {kind: url for kind, _, url in SCHOOL_LAYERS}, "schools": schools}, separators=(",", ":")) + "\n")
    (ROOT / "organizations.json").write_text(json.dumps({"checked": str(date.today()), "sources": dict(ORG_PAGES), "organizations": orgs}, separators=(",", ":")) + "\n")
    print(f"{len(schools)} school locations ({sum(x['type']=='private' for x in schools)} private, {sum(x['type']=='public' for x in schools)} public); {len(orgs)} unique scholarship organizations")

if __name__ == "__main__":
    main()
