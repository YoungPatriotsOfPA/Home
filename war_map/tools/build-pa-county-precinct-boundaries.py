"""Build the current county overlays from public ArcGIS GeoJSON features.

Inputs are the county feature arrays in EPSG:4326 and the November directory.
The expected precinct totals come from Pennsylvania's Nov. 6 reporting PDF.
Requires Shapely 2.
"""
import argparse
import json
from math import atan, degrees, sinh
import re
from collections import defaultdict
from pathlib import Path

from shapely import make_valid, set_precision, symmetric_difference_all, union_all
from shapely.geometry import Polygon, mapping, shape

STATE_REPORT = "https://www.pa.gov/content/dam/copapwp-pagov/en/vote/elections/pados_enrsupplementalboard_2026general.pdf"
SOURCES = {
    "Mifflin": (
        26, "precinct",
        "https://gis.mifflincountypa.gov/arcgis/rest/services/Hosted/voting_districts/FeatureServer/0",
    ),
    "Juniata": (
        18, "District",
        "https://www.arcgis.com/home/item.html?id=2de742c066b8484e8cfbf453d33fdc11",
    ),
    "McKean": (
        42, "vote00",
        "https://gis.mckeancountypa.gov/server/rest/services/Voter_Polling_Place_and_Precinct_Map/FeatureServer/5",
    ),
    "Somerset": (
        67, "PLACE",
        "https://services7.arcgis.com/3t8a8pNihhGS6bDO/arcgis/rest/services/Somerset_County_Polling_Locations_WFL1/FeatureServer/1",
    ),
    "Bedford": (
        40, "name",
        "https://services2.arcgis.com/tXFMtuwRfEDEFdnG/arcgis/rest/services/Voting_Precinct/FeatureServer/0",
    ),
    "Clarion": (
        40, "DESIGNATIO",
        "https://services1.arcgis.com/vPnMbqTxbhNgGUqs/arcgis/rest/services/Map_WFL1/FeatureServer/11",
    ),
    "Franklin": (
        73, "PRECINCTID",
        "https://fcgis.franklincountypa.gov/fcgishosting/rest/services/FranklinGIS/ReferenceLayers/MapServer/6",
    ),
    "Huntingdon": (
        58, "NAME1_",
        "https://services3.arcgis.com/liWtJPxLI3mlx8pH/arcgis/rest/services/VotingBoundaries/FeatureServer/0",
    ),
    "Lawrence": (
        74, "PRECINCTID",
        "https://services6.arcgis.com/SPg6lw9jlYmTOiLi/arcgis/rest/services/ElectoralDistricts/FeatureServer/1",
    ),
    "Potter": (
        32, "Label",
        "https://services3.arcgis.com/vqFmmrJngO1NzsuX/arcgis/rest/services/Voter_WFL/FeatureServer/1",
    ),
    "Tioga": (
        41, "NAME",
        "https://tiogagis.tiogacountypa.us/arcgis2017/rest/services/18_Voting_Districts_HST/MapServer/0",
    ),
    "Carbon": (
        51, "DISTRICT",
        "https://gis.carboncounty.com/arcgis/rest/services/Temporary_Precinct_Location_Map_Publishing_Map_Apr072021/MapServer/1",
    ),
    "Lebanon": (
        60, "DIST",
        "https://utility.arcgis.com/usrsvcs/servers/9ce45f507ff64c5a9e1ea666940b4cc3/rest/services/Voting_Data/Districts_PollingPlaces22_SVC/MapServer/1",
    ),
    "Mercer": (
        90, "PollingPlaceUID",
        "https://gis.mercercountypa.gov/mercserver/rest/services/ElectionGeography/FeatureServer/1",
    ),
    "Allegheny": (
        1327, "MWD_PAD_1",
        "https://services1.arcgis.com/vdNDkVykv9vEWFX4/arcgis/rest/services/Allegheny_County_Election_Districts/FeatureServer/0",
    ),
    "Berks": (
        202, "PREC_ID",
        "https://services3.arcgis.com/dGYe1jDYrTw1wwpc/ArcGIS/rest/services/Berks_County_Election_Precincts_Public/FeatureServer/0",
    ),
    "Montgomery": (
        428, "Precinct_Number",
        "https://gis.montcopa.org/arcgis/rest/services/Voters/Montgomery_County_Voting_Districts/FeatureServer/1",
    ),
    "Philadelphia": (
        1703, "division_num",
        "https://services.arcgis.com/fLeGjb7u4uXqeF9q/arcgis/rest/services/Political_Divisions/FeatureServer/0",
    ),
    "Bucks": (
        304, "precinctid",
        "https://services3.arcgis.com/SP47Tddf7RK32lBU/arcgis/rest/services/Bucks_County_Voting_Precincts/FeatureServer/0",
    ),
    "Chester": (
        230, "PRECINCTID",
        "https://services.arcgis.com/G4S1dGvn7PIgYd6Y/arcgis/rest/services/ElectionPollingPlaces/FeatureServer/1",
    ),
    "Crawford": (
        61, "PRECINCT_NAME",
        "https://gis.crawfordcountypa.net/arcgis/rest/services/Open_Data/FeatureServer/3",
    ),
    "Cumberland": (
        118, "District",
        "https://services1.arcgis.com/1Cfo0re3un0w6a30/arcgis/rest/services/Voting_Precincts/FeatureServer/0",
    ),
    "Dauphin": (
        158, "PRECINCT_I",
        "https://services2.arcgis.com/EEtiX55QzkHKYQKY/arcgis/rest/services/DC_VotingDistricts/FeatureServer/0",
    ),
    "Forest": (
        9, "MCN",
        "https://maps.pasda.psu.edu/ArcGIS/rest/services/pasda/ForestCounty/MapServer/5",
    ),
    "Lancaster": (
        241, "VR_DISTRICT",
        "https://services1.arcgis.com/I6XnrlnguPDoEObn/ArcGIS/rest/services/VotingDistricts/FeatureServer/1",
    ),
    "Monroe": (
        55, "precinctid",
        "https://services6.arcgis.com/AISpg3PNp6bMI13R/arcgis/rest/services/ElectionGeography_public_5f2acfab30e74ed7b79c7ed270b96f8a/FeatureServer/1",
    ),
    "Northampton": (
        155, "PRECINCTID",
        "https://gis.northamptoncounty.org/arcgisweb/rest/services/ElectionAdmin/ElectoralDistricts/MapServer/9",
    ),
    "Pike": (
        17, "LABEL",
        "https://services6.arcgis.com/xIGA1KfsQZHmSD90/arcgis/rest/services/Pike_County_Voting_Districts/FeatureServer/0",
    ),
    "York": (
        162, "PRECINCT_ID",
        "https://arcweb1.ycpc.org/server/rest/services/OPEN_DATA/DIST_Precinct/FeatureServer/0",
    ),
    "Blair": (
        93, "NAME",
        "https://gis.blaircountypa.gov/server/rest/services/EVR_FMPP/FeatureServer/2",
    ),
    "Butler": (
        95, "PRECINCT",
        "https://services9.arcgis.com/5VOhDgerxIw33LoH/ArcGIS/rest/services/ELECTION_POLLING_LOCATIONS_2025/FeatureServer/4",
    ),
    "Centre": (
        87, "Precinct",
        "https://gissites4.centrecountypa.gov/arcgis/rest/services/OpenData/MapServer/22",
    ),
    "Clinton": (
        33, "VOTING_DIS",
        "https://services1.arcgis.com/Ru6ecPOBfY5kiCIx/arcgis/rest/services/VOTING_DISTRICTS/FeatureServer/0",
    ),
    "Clearfield": (
        63, "PCT",
        "https://arcgis.clearfieldco.org/ccserver/services/Hosted/Voting_Precincts/MapServer/WFSServer",
    ),
    "Erie": (
        149, "precinctid",
        "https://services8.arcgis.com/15sffEBrvVwNdaNA/arcgis/rest/services/ElectionGeography_public_38611594b4cf42ab8961883f0b8d1282/FeatureServer/1",
    ),
    "Lehigh": (
        158, "PRECINCTID",
        "https://services1.arcgis.com/XWDNR4PQlDQwrRCL/arcgis/rest/services/Precincts2/FeatureServer/0",
    ),
    "Schuylkill": (
        125, "name2_",
        "https://services.co.schuylkill.pa.us/arcgis/rest/services/Hosted/Election_Precincts/FeatureServer/0",
    ),
    "Lycoming": (
        80, "code_1",
        "https://gis.lyco.org/arcgis/rest/services/Hosted/Voting_Public_View/FeatureServer/1",
    ),
    "Northumberland": (
        74, "PRECINCTID",
        "https://gis.norrycopa.net/arcgis/rest/services/Projects/VotingPrecincts/MapServer/1",
    ),
    "Snyder": (
        25, "NAME",
        "https://mapservices.pasda.psu.edu/server/rest/services/pasda/SnyderCounty/MapServer/11",
    ),
    "Union": (
        26, "NAME",
        "https://mapservices.pasda.psu.edu/server/rest/services/pasda/UnionCounty/MapServer/11",
    ),
    "Wayne": (
        35, "NAME",
        "https://services1.arcgis.com/VMKRr2Ecl6EFwJpm/arcgis/rest/services/VotingDistricts_Polling_School/FeatureServer/0",
    ),
    "Wyoming": (
        28, "WARD",
        "https://services.arcgis.com/0POQ0PQT9pHLMnL2/arcgis/rest/services/VOTING_gdb/FeatureServer/1",
    ),
}
# Verify the GIS corrections against the November state polling-place codes.
BERKS_CODES = {
    "EXETER 10-1": "430010", "EXETER 10-2": "430010",
    "PERRY 1-1": "700001", "PERRY 1-2": "700001",
    "ROCKLAND 2": "750002", "SINKING SPRING 2": "790002",
}
MONTGOMERY_CODES = {"MONTGOMERY 3": "460003", "MONTGOMERY 7": "460007"}


def normalized_label(county, value):
    label = value.upper().strip()
    if county == "Mifflin":
        label = re.sub(r"\b(TOWNSHIP|BOROUGH|BORO)\b", "", label)
        label = label.replace("REEDSVILLE/BV", "REEDSVILLE/BIG VALLEY")
    if county == "Blair":
        label = re.sub(r"\b(TOWNSHIP|BOROUGH|TWP|BORO)\b", "", label)
        label = re.sub(r"\b(WARD|WD)\b", "W", label)
        label = re.sub(r"\b(PRECINCT|PCT)\b", "P", label)
        label = re.sub(r"\b(DISTRICT|DIST)\b", "D", label)
        if not label.startswith("ALTOONA"):
            label = re.sub(r"\b(D|P) (?=\d)", "", label)
        label = re.sub(r"\b0+(?=\d)", "", label)
        label = re.sub(r"^ALTOONA W 1 P 1$", "ALTOONA W 1", label)
    if county == "Butler":
        label = re.sub(r"\bPREC\b", "", label)
    if county == "Clinton":
        label = label.replace("TOWNSHIP", "TWP").replace("EAST KEATING TWP", "NOYES TWP")
        label = label.replace("FIRST", "1ST").replace("SECOND", "2ND").replace("THIRD", "3RD")
        label = label.replace("FOURTH", "4TH").replace("FIFTH", "5TH")
        label = label.replace("PINE CREEK TWP II", "PINE CREEK 2").replace("PINE CREEK TWP I", "PINE CREEK 1")
    if county == "Crawford":
        label = re.sub(r"^(E|N|S) ", lambda match: {"E": "EAST ", "N": "NORTH ", "S": "SOUTH "}[match[1]], label)
        label = label.replace("BLOOMING VAL.", "BLOOMING VALLEY").replace("CAMBRIDGE SPG", "CAMBRIDGE SPRINGS")
        label = label.replace("VENANGOBORO", "VENANGO BORO")
        label = re.sub(r"(?<=\d)(ST|ND|RD|TH)\b", "", label)
        label = re.sub(r"\b(WARD|DISTRICT)\b", "", label)
        label = re.sub(r"(?<!VENANGO)(?<!WOODCOCK) TWP$", "", label)
    if county == "Forest":
        label = label.replace("TOWNSHIP", "TWP").replace("BOROUGH", "BORO")
    if county in {"Snyder", "Union"}:
        label = re.sub(r"\b(TWP|TWSP|TOWNSHIP|BORO|BOROUGH|DISTRICT|WARD|NO)\b", "", label)
        label = re.sub(r"(?<=\d)(ST|ND|RD|TH)\b", "", label)
        label = label.replace("INDEPENDANT", "1").strip()
        if county == "Union" and label == "UNION":
            label = "UNION 1"
    if county == "Wayne":
        label = label.replace("TOWNSHIP", "TWP").replace("BOROUGH", "BORO")
        if label == "FORMER CONVENT":
            label = "STARRUCCA BORO"
    if county == "Wyoming":
        label = label.replace(" DIST ", " #").replace(" TOWNSHIP DISTRICT", " TOWNSHIP")
    if county == "Somerset" and label.startswith("ADDISON "):
        label = label.replace("TOWNSHIP", "TWP").replace("BOROUGH", "BORO")
        return re.sub(r"[^A-Z0-9]", "", label)
    if county in {"Juniata", "Somerset"}:
        label = re.sub(r"(?<=\d)(ST|ND|RD|TH)\b", "", label)
        label = re.sub(r"\b(TWP|BORO|TOWNSHIP|BOROUGH|WARD|WD|DISTRICT|DIST|NO)\b", "", label)
        if county == "Juniata" and label.strip() == "TUSCARORA":
            label = "TUSCARORA/TUSCARORA"
    if county == "Potter":
        label = re.sub(r"\b(TOWNSHIP|BOROUGH|WARD)\b", lambda m: {"TOWNSHIP": "TWP", "BOROUGH": "BORO", "WARD": ""}[m[1]], label)
        label = re.sub(r"^COUDERSPORT(?=,)", "COUDERSPORT BORO", label)
    if county == "Tioga":
        label = re.sub(r"\b(BORO|VTD)\b", "", label)
        label = re.sub(r"\bWD\b", "WARD", label)
        label = re.sub(r"\b0+(?=\d)", "", label)
        if re.fullmatch(r" *WESTFIELD TWP +1 *", label):
            label = "WESTFIELD TWP"
    if county == "Pike":
        label = label.replace("BOROUGH", "BORO").replace("TOWNSHIP", "TWP")
        if not label.startswith(("MILFORD", "MATAMORAS")):
            label = label.replace(" TWP", "")
    return re.sub(r"[^A-Z0-9]", "", label)


LAYER_NOTES = {
    "Mifflin": "All 26 precincts in the county’s 2026 election viewer match the November polling-place list.",
    "Juniata": "The county’s published election map has an outline for each of the 18 November precincts, including both Tuscarora voting districts.",
    "McKean": "All 42 precinct codes in the county GIS match the November 2026 state registration file.",
    "Somerset": "The county polling precinct map matches all 67 November precinct names. Separate map pieces of Jefferson, Middlecreek, and Seven Springs are grouped by precinct.",
    "Bedford": "All 40 county election map polygons match the November polling list using the codes in their displayed names.",
    "Clarion": "The county GIS matches the November precinct codes. Monroe Township and the Oak Hall school-district entry share one reporting precinct and are drawn as one outline.",
    "Franklin": "The county’s published local election boundaries match all 73 November 2026 polling codes.",
    "Huntingdon": "All 58 county GIS precincts match the November 2026 polling codes.",
    "Lawrence": "The county GIS matches all 74 November 2026 polling codes. Separate GIS pieces of Taylor District 1 and Shenango District 3 are combined by precinct.",
    "Potter": "The county election map matches all 32 November precincts. The two older Sharon Township areas form one reporting precinct.",
    "Tioga": "All 41 precinct names in the county GIS match November 2026 polling records.",
    "Carbon": "All 51 precinct codes in the county GIS match the November 2026 polling records.",
    "Lebanon": "All 60 precinct codes in the county election information map match the November 2026 polling records.",
    "Mercer": "All 90 precinct codes in the county GIS match the November 2026 polling records, including the Wheatland precinct in Hermitage.",
    "Blair": "Tunnelhill’s Blair County portion shares the Allegheny Township District 4 reporting precinct. County GIS labels and statewide geography resolve conflicting GIS IDs in Altoona Ward 5 and Greenfield.",
    "Butler": "The county’s public election GIS matches all 95 November 2026 precincts by name.",
    "Centre": "The map shows November 2026 precincts. College West has one outline for two polling codes. The county began a separate change process for Ferguson Township in October.",
    "Clinton": "East Keating joined Noyes Township. The former GIS shapes are combined into one Noyes precinct, matching the county’s November reporting.",
    "Clearfield": "The county’s 2026 GIS includes all eight districts of the consolidated City of DuBois. All 63 county precinct codes match the November polling-place file.",
    "Lehigh": "The county GIS shows 158 whole precincts. Three additional school-district codes in the November polling-place file share those precincts.",
    "Schuylkill": "County GIS is matched to November precincts by municipality and district name. South Manheim’s two GIS features form one precinct.",
    "Northumberland": "The county GIS matches all 74 November precinct codes. The source also includes part of Pillow Borough, which has no Northumberland polling code.",
    "Lycoming": "The county voting map shows 80 precincts. Williamsport shapes are matched by the ward labels because the county GIS and state polling file use different numbering.",
    "Union": "County GIS shows 27 features, including two parts of Union Township. Those appear as one outline to match the state’s 26 reporting precincts.",
    "Wayne": "The county GIS shows 35 whole precincts. Mount Pleasant appears as one township precinct with two school-district entries in the state registration data.",
    "Wyoming": "The county GIS shows 28 whole precincts. Windham Township is shown as one precinct across its two school-district codes.",
    "Bucks": "County GIS shows 304 whole precincts. The state polling file lists extra school-district subcodes for Hilltown Fairhill 2 and New Britain West 2.",
    "Lancaster": "The county GIS and polling-place files match, including Lancaster City’s 7th Ward, 8th Precinct school-district portions.",
    "York": "The county GIS and the state reporting count both include two portions of Jackson District 1. The polling-place list uses one code for both.",
}


def schuylkill_key(municipality, district):
    municipality = municipality.upper().strip().replace("ST.", "SAINT").replace("MT.", "MOUNT")
    ambiguous = municipality.startswith(("MAHANOY ", "TREMONT "))
    if ambiguous:
        municipality = re.sub(r"\b(TWP|BORO)\b", lambda m: {"TWP": "TOWNSHIP", "BORO": "BOROUGH"}[m[1]], municipality)
    else:
        municipality = re.sub(r"\b(TWP|BORO|TOWNSHIP|BOROUGH|CITY)\b", "", municipality)
    district = district.upper().strip()
    if re.match(r"^[A-Z ]+(?:TWP|BORO|TOWNSHIP|BOROUGH)\.?$", district):
        district = ""
    district = district.replace("FIRST", "1").replace("SECOND", "2")
    district = re.sub(r"(?<=\d)(ST|ND|RD|TH)\b|\b(PRECINCT|PREC|WARD|DISTRICT|DIST)\b", "", district)
    return municipality.strip(), re.sub(r"[^A-Z0-9]", "", district)


def county_code(county, row, code_field):
    code = row[code_field]
    if county == "Bedford":
        return code.split(maxsplit=1)[0]
    if county == "Clarion":
        return str(code).replace(".", "").removesuffix("-2")
    if county == "Franklin":
        return f"{int(code):03d}"
    if county == "Huntingdon":
        return str(code).zfill(2)
    if county == "Potter":
        if row["MUNICIPAL1"] == "SHARON":
            return "SHARON TWP"
        ward = row["WARD"].strip()
        return f"{code} {ward}" if ward else code
    if county == "Carbon":
        municipality, separator, district = str(code).partition("-")
        return municipality.zfill(2) + (f"-{int(district)}" if separator else "")
    if county in {"Lebanon", "Mercer"}:
        return str(code).replace("-", "")
    if county == "Blair" and row["PRECINCTID"] == "25_01":
        return "ALLEGHENY - 4"
    if county == "Montgomery":
        if code is None:
            return MONTGOMERY_CODES[row["Sure_System_Name"]]
        if str(code).isdigit():
            return str(code).zfill(6)
    if county == "Berks":
        if code == 0 and row["NAME"] == "ADAMSTOWN 1":
            # The Berks GIS contains a municipal fragment with no Berks polling code.
            return None
        return BERKS_CODES.get(row["NAME"], str(code))
    if county in {"Bucks", "Northampton"}:
        return str(code).split("-")[0]
    if county == "Northumberland":
        if str(code).strip() in {"DC", "0DC"} and row["NAME"] == "PILLOW BOROUGH":
            return None
        return str(code).strip().zfill(2)
    if county == "Monroe":
        return re.sub(r"-(?=[A-Z]$)", "", str(code))
    if county == "Lancaster":
        district, _, split = str(code).partition(".")
        return district.zfill(4) + (f"-{split}" if split and split != "0" else "")
    if county == "Dauphin":
        if row["MCD_NAME"] == "SUSQUEHANNA TWP":
            return f"56{int(row['NAME2'].split()[-1]):02}00"
        return {"190201": "190200", "230300": "230200"}.get(code, code)
    if county == "Centre":
        return str(code).zfill(2)
    if county == "Clearfield":
        return code.split("-")[-1]
    if county == "Lycoming" and row["mfull"] == "Williamsport City":
        return f"60{int(row['ward_1'].split()[-1]):02}"
    if county == "Erie":
        municipality, ward, district = code.split("-")
        identifier = municipality.zfill(2) + ward + district.zfill(2)
        return "40001" if identifier == "40000" else identifier
    if county == "York":
        return code if code.startswith("330001-") else code.split("-")[0]
    return str(code)


def polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygon_parts(part)


def build(county, source, polling_sites, registration_districts=()):
    expected, code_field, url = SOURCES[county]
    precincts = {}
    for *_, codes in polling_sites:
        for code, name in codes:
            code = code.strip()
            if code in precincts and precincts[code] != name:
                raise ValueError(f"Conflicting labels for {county} precinct {code}")
            precincts[code] = name
    if county == "Bucks":
        for code in ("15022A", "26022A"):
            if code not in precincts or code[:-1] not in precincts:
                raise ValueError(f"Missing expected school-district split {code}")
            del precincts[code]
    if county == "Clarion":
        if precincts.pop("1901-2") != "OAK HALL" or precincts["1901"] != "MONROE TWP.":
            raise ValueError("Expected Monroe Township’s Oak Hall school-district portion")
    if county == "Centre":
        if not precincts.pop("44-2").startswith("44-2 College"):
            raise ValueError("Expected the additional College West polling code")
    if county == "Lehigh":
        for code in ("011704P", "011802P", "011905S"):
            if code not in precincts or code[:-1] not in precincts:
                raise ValueError(f"Missing expected school-district split {code}")
            del precincts[code]
    if county == "Union":
        if not precincts.pop("090002").startswith("UNION TWSP"):
            raise ValueError("Expected the second Union Township polling code")
    if county == "Wayne":
        if not precincts.pop("380").startswith("MOUNT PLEASANT") or not precincts["230"].startswith("MOUNT PLEASANT"):
            raise ValueError("Expected two Mount Pleasant polling codes")
        precincts["230"] = "MOUNT PLEASANT TOWNSHIP"
    if county == "Wyoming":
        if not precincts.pop("30").startswith("WINDHAM") or not precincts.pop("31").startswith("WINDHAM"):
            raise ValueError("Expected two Windham school-district codes")
        precincts["30"] = "WINDHAM TOWNSHIP"
    if county == "York":
        jackson = precincts.pop("330001")
        precincts.update({f"330001-{split}": f"{jackson} (GIS portion {split})" for split in (1, 2)})

    if county == "McKean":
        precincts = dict(registration_districts)
    label_codes = {normalized_label(county, name): code for code, name in precincts.items()}
    if county == "Schuylkill":
        schuylkill_codes = defaultdict(dict)
        for code, name in precincts.items():
            municipality, district = schuylkill_key(*re.split(r"\s*-\s*", name, maxsplit=1))
            schuylkill_codes[municipality][district] = code
    groups = defaultdict(list)
    excluded = []
    for feature in source:
        code = county_code(county, feature["properties"], code_field)
        if county in {"Blair", "Butler", "Clinton", "Crawford", "Forest", "Juniata", "Mifflin", "Pike", "Potter", "Snyder", "Somerset", "Tioga", "Union", "Wayne", "Wyoming"}:
            code = label_codes.get(normalized_label(county, code), code)
        if county == "Schuylkill":
            municipality, district = schuylkill_key(code, feature["properties"]["name1_"])
            candidates = schuylkill_codes[municipality]
            code = next(iter(candidates.values())) if len(candidates) == 1 else candidates[district]
        parts = polygon_parts(make_valid(shape(feature["geometry"])))
        polygons = [set_precision(part, 0.0000001) for part in parts]
        if code is None:
            excluded.extend(polygons)
        else:
            groups[code].extend(polygons)

    if len(groups) != expected or groups.keys() != precincts.keys():
        raise ValueError(f"{county}: missing {precincts.keys() - groups.keys()}, extra {groups.keys() - precincts.keys()}")

    features = []
    for code, parts in sorted(groups.items()):
        geometry = union_all(parts)
        if geometry.is_empty or not geometry.is_valid or geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"Invalid geography for {county} precinct {code}")
        name = precincts[code]
        if county == "Philadelphia":
            name = f"Ward {int(code[:2])}, Division {int(code[2:])}"
        features.append({
            "type": "Feature",
            "properties": {"id": code, "name": name},
            "geometry": mapping(geometry),
        })

    dataset = {
        "type": "FeatureCollection",
        "sources": [url, STATE_REPORT],
        "checked": "2026-12-01",
        "features": features,
    }
    if county == "Clinton":
        dataset["sources"].append("https://www.pa.gov/content/dam/copapwp-pagov/en/oa/documents/programs/information-technology/documents/geoboardquarterlymeeting_20260820_slides.pdf#page=64")
    if county in LAYER_NOTES:
        dataset["note"] = LAYER_NOTES[county]
    if excluded:
        dataset["unlabeledSourceArea"] = mapping(union_all(excluded))
    return dataset


def juniata_features(webmap):
    district_layer, = (s for layer in webmap["operationalLayers"]
                      for s in layer.get("featureCollection", {}).get("layers", [])
                      if s["featureSet"]["geometryType"] == "esriGeometryPolygon")
    if district_layer["layerDefinition"]["extent"]["spatialReference"]["latestWkid"] != 3857:
        raise ValueError("Juniata precinct web map should use Web Mercator")
    radius = 6378137
    for feature in district_layer["featureSet"]["features"]:
        rings = feature["geometry"]["rings"]
        # The embedded feature collection stores outer and interior rings together.
        parts = [Polygon([(degrees(x / radius), degrees(atan(sinh(y / radius)))) for x, y in ring])
                 for ring in rings]
        geometry = symmetric_difference_all(parts)
        yield {"geometry": mapping(geometry), "properties": feature["attributes"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path, help="Folder containing <County>.json arrays of ArcGIS GeoJSON features")
    parser.add_argument("precinct_dir", type=Path, help="Directory containing november-2026.json and receiving overlays")
    parser.add_argument("counties", nargs="*", metavar="COUNTY")
    args = parser.parse_args()
    directory = json.loads((args.precinct_dir / "november-2026.json").read_text())
    for county in args.counties or SOURCES:
        source = json.loads((args.source_dir / f"{county}.json").read_text())
        if county == "Juniata" and isinstance(source, dict) and "operationalLayers" in source:
            source = juniata_features(source)
        elif isinstance(source, dict):
            source = source["features"]
        records = directory["counties"][county]
        layer = build(county, source, records["pollingSites"], records["districts"])
        output = args.precinct_dir / f"{county.lower()}-boundaries.geojson"
        output.write_text(json.dumps(layer, separators=(",", ":")) + "\n")
        print(f"{county}: {len(layer['features'])} precinct boundaries")
