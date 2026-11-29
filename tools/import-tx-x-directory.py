#!/usr/bin/env python3
"""Import the Texas LRL's X directory and assess original posts in cached public X previews."""

import argparse
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from html import unescape
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import sys
import unicodedata

ORIGIN = "https://lrl.texas.gov/legeleaders/members/twitterDirectory.cfm"
ROW = re.compile(
    r'<td>([^<]+)</td>\s*<td>([HS])</td>\s*<td><a href="https?://(?:twitter\.com|x\.com)/([a-zA-Z0-9_]{1,15})"'
)
CHAMBERS = {"H": "lower", "S": "upper"}
# Directory display names checked against the same member in the atlas roster.
ALIASES = {
    "cecil bell jr": "Cecil Bell",
    "john h bucy iii": "John Bucy",
    "benjamin bumgarner": "Ben Bumgarner",
    "angie chen button": "Angie Button",
    "harold v dutton jr": "Harold Dutton",
    # The official House profile and existing roster image share member ID 4480.
    "caroline fairly": "Caroline Dunmoyer",
    "erin elizabeth gamez": "Erin Gámez",
    "cassandra garcia hernandez": "Cas Garcia Hernandez",
    "r d bobby guerra": "Bobby Guerra",
    "juan chuy hinojosa": "Chuy Hinojosa",
    "jolanda jo jones": "Jo Jones",
    "lois w kolkhorst": "Lois Kolkhorst",
    "brett w ligon": "Brett Ligon",
    "aj louderback": "A.J. Louderback",
    "armando martinez": "Mando Martinez",
    "don mclaughlin jr": "Don McLaughlin",
    "sergio munoz jr": "Sergio Muñoz",
    "richard pena raymond": "Richard Raymond",
    "ramon romero jr": "Ramon Romero",
    "lauren a simmons": "Lauren Simmons",
    "carl h tepper": "Carl Tepper",
    "terry m wilson": "Terry Wilson",
}


def normalize(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def write_json(path, data, *, compact=False):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":") if compact else None,
                               indent=None if compact else 2) + "\n")


def import_accounts(roster, directory_html, checked):
    people = defaultdict(list)
    for person in roster["people"]:
        people[(person["chamber"], normalize(person["name"]))].append(person)
    rows = ROW.findall(directory_html)
    if not rows:
        raise ValueError("No account rows found in the Texas Legislative Reference Library directory")
    evidence = {}
    seen = {}
    for name, chamber, handle in rows:
        name = normalize(unescape(name))
        key = CHAMBERS[chamber], normalize(ALIASES.get(name, name))
        matches = people[key]
        if len(matches) != 1 or handle.lower() in seen:
            raise ValueError(f"Ambiguous or missing Texas roster join: {name} / {handle}")
        member = matches[0]
        identity = member["id"]
        source = {"handle": handle, "origin": ORIGIN, "source_checked_at": checked}
        evidence.setdefault(identity, []).append(source)
        accounts = {item["handle"].lower(): item for item in member.get("x", [])}
        accounts[handle.lower()] = source
        member["x"] = list(accounts.values())
        # Use the separately confirmed official display name for the profile check.
        profile_name = "Caroline Fairly" if name == "caroline fairly" else member["name"]
        seen[handle.lower()] = (identity, profile_name)
    return evidence, seen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--html", type=Path, required=True, help="Saved official Texas LRL directory HTML")
    parser.add_argument("--x-cache", type=Path, required=True, help="Cached <handle>.html or <handle>.error files")
    parser.add_argument("--checked", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    checked = args.checked.isoformat()
    sys.dont_write_bytecode = True
    spec = spec_from_file_location("atlas_x_activity", args.repo / "tools/build-state-x-activity.py")
    scanner = module_from_spec(spec)
    spec.loader.exec_module(scanner)
    base = args.repo / "state-directory"
    names = ["tx.json", "official-x-sources.json", "x-activity.json"]
    roster, source, snapshot = [json.loads((base / name).read_text()) for name in names]
    evidence, seen = import_accounts(roster, args.html.read_text(), checked)
    source["states"]["tx"] = evidence
    source.setdefault("state_checked_at", {})["tx"] = checked
    window_start = date.fromisoformat(snapshot["window_start"])
    window_end = date.fromisoformat(snapshot["window_end"])
    lower = int(datetime.combine(window_start, time.min, scanner.EASTERN).timestamp() * 1000)
    upper = int(datetime.combine(window_end + timedelta(days=1), time.min, scanner.EASTERN).timestamp() * 1000)
    global_accounts = scanner.roster_accounts(base)
    snapshot.setdefault("reviewed_at_by_state", {})["tx"] = checked
    observed = 0
    for handle, (identity, name) in seen.items():
        if any(member_id != identity for _, member_id in global_accounts.get(handle, {})):
            raise ValueError(f"Handle already attributed to another member: {handle}")
        old = snapshot["accounts"].get(handle)
        if old and old.get("member_id") not in (None, identity):
            raise ValueError(f"Cannot replace unrelated X observation: {handle}")
        path = args.x_cache / (handle + ".html")
        if path.is_file():
            found = scanner.assess(path.read_text(errors="replace"), handle, name, lower, upper)
        elif path.with_suffix(".error").is_file():
            found = {"status": "unavailable"}
        else:
            raise ValueError(f"Missing public X request result for {handle}")
        observed += "latest_post_url" in found
        snapshot["accounts"][handle] = {**found, "member_id": identity, "checked_at": checked}
    snapshot["accounts"] = dict(sorted(snapshot["accounts"].items()))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, data in zip(names, (roster, source, snapshot)):
        write_json(args.output / name, data, compact=name == "tx.json")
    print(f"Texas: {len(evidence)} members, {len(seen)} sourced X links, {observed} original posts observed in the dated window")


if __name__ == "__main__":
    main()
