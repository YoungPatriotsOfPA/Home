"""Build public state rosters from Open States CSVs and the official NJ roster."""
import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
NJ_SOURCE = "https://www.njleg.state.nj.us/legislative-roster"
OH_STIDHAM = {
    "id": "oh-house-caleb-stidham", "name": "Caleb Stidham", "chamber": "lower",
    "district": "89", "party": "Republican", "profile": "https://ohiohouse.gov/members/caleb-stidham",
    "source": "https://ohiohouse.gov/members/caleb-stidham/news/caleb-stidham-appointed-as-state-representative-for-the-89th-house-district-149413",
}
X_HOSTS = {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}


def https_links(text):
    return list(dict.fromkeys(url.strip() for url in text.split(";")
                              if url.strip().startswith("https://")))


def handle(value):
    value = value.split("?")[0].strip().lstrip("@")
    return value if re.fullmatch(r"[A-Za-z0-9_]{1,15}", value) else None


def next_data(path):
    return json.loads(re.search(
        r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', path.read_text()
    )[1])["props"]["pageProps"]


def open_states_people(path):
    with path.open(newline="") as file:
        for row in csv.DictReader(file):
            if not all(row[key] for key in ("name", "current_chamber", "current_district")):
                continue
            links = https_links(row["links"])
            profile = next((url for url in links if "/members/" in url), None)
            account = handle(row["twitter"])
            member = {
                "id": row["id"], "name": row["name"], "chamber": row["current_chamber"],
                "district": row["current_district"], "party": row["current_party"],
            }
            if profile or links:
                member["profile"] = profile or links[0]
            if row["image"].startswith("https://"):
                member["image"] = row["image"]
            if account:
                member["x"] = [{"handle": account, "origin": "Open States"}]
            yield member


def merge_official_accounts(people, sources):
    """Prefer an official source for a handle that is also in Open States."""
    for member in people:
        official = sources.get(member["id"])
        if not official:
            continue
        accounts = {a["handle"].lower(): a for a in member.get("x", [])}
        accounts.update((a["handle"].lower(), a) for a in official)
        member["x"] = list(accounts.values())


def nj_people(roster, profiles, sources):
    rows = next_data(roster)["legrosterData"][0]
    for row in rows:
        if row["VacantSort"] or not row["BioLink"]:
            continue
        identity = row["BioLink"].split("/")[2]
        member = {
            "id": "nj-" + identity,
            "name": " ".join(str(row[key]).strip() for key in
                             ("First_Name", "Middle_Name", "Last_Name", "Suffix") if row[key]),
            "chamber": "upper" if row["RosterHouseCode"] == "S" else "lower",
            "district": str(row["Roster_District"]),
            "party": row["PartyDescription"],
            "profile": "https://www.njleg.state.nj.us" + row["BioLink"],
        }
        accounts = list(sources.get(member["id"], []))
        if profiles and (page := profiles / (identity + ".html")).exists():
            html = page.read_text()
            for url in https_links(";".join(re.findall(r'href="(https://[^"]+)"', html))):
                parts = urlsplit(url)
                if parts.hostname in X_HOSTS and (name := handle(parts.path.strip("/"))):
                    if name.lower() not in {"njleg", "njlegislature", "ols_leginfo", "share", "intent"}:
                        accounts.append({"handle": name, "origin": member["profile"]})
        if accounts:
            member["x"] = list({a["handle"].lower(): a for a in accounts}.values())
        yield member


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_directory", type=Path)
    parser.add_argument("--nj-roster", type=Path)
    parser.add_argument("--nj-profiles", type=Path)
    parser.add_argument("--nj-x-sources", type=Path, default=ROOT / "state-directory/nj-x-sources.json")
    parser.add_argument("--official-x-sources", type=Path,
                        default=ROOT / "state-directory/official-x-sources.json")
    parser.add_argument("--checked", required=True)
    args = parser.parse_args()
    states = json.loads((ROOT / "us-states.json").read_text())
    destination = ROOT / "state-directory"
    destination.mkdir(exist_ok=True)
    official = json.loads(args.official_x_sources.read_text())["states"]
    for state in states:
        code = state["code"]
        csv_source = f"https://data.openstates.org/people/current/{code.lower()}.csv"
        people = list(open_states_people(args.csv_directory / (code + ".csv")))
        source = csv_source
        if code == "NJ" and args.nj_roster:
            accounts = json.loads(args.nj_x_sources.read_text())["accounts"]
            people = list(nj_people(args.nj_roster, args.nj_profiles, accounts))
            source = NJ_SOURCE
        if code == "OH" and args.checked == "2026-11-28" and not any(
            p["chamber"] == "lower" and p["district"] == "89" for p in people
        ):
            people.append(OH_STIDHAM)
        merge_official_accounts(people, official.get(code.lower(), {}))
        if not people or len({p["id"] for p in people}) != len(people):
            raise ValueError(f"{code}: empty roster or duplicate member IDs")
        result = {"checked_at": args.checked, "source": source, "people": people}
        (destination / (code.lower() + ".json")).write_text(
            json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
