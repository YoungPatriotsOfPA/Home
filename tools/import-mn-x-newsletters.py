#!/usr/bin/env python3
"""Seed Minnesota X links from legislative newsletters and check public post previews."""

import argparse
from datetime import date, datetime, time, timedelta
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

NEWSLETTERS = {
    "Emma Greenman": ("emmagreenman", "https://www.house.mn.gov/members/profile/news/15552/35934"),
    "Isaac Schultz": ("ImSchultz", "https://content.govdelivery.com/accounts/MNHOUSEGOP/bulletins/3a9097a"),
    "Tom Murphy": ("TomMurphyMN", "https://www.house.mn.gov/members/profile/news/15596/51612"),
    "Pam Altendorf": ("PamAltendorf", "https://www.house.mn.gov/members/profile/news/15602/52026"),
}


def write_json(path, data, *, compact=False):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=None if compact else 2,
                               separators=(",", ":") if compact else None) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--newsletters", type=Path, required=True)
    parser.add_argument("--x-cache", type=Path, required=True)
    parser.add_argument("--checked", type=date.fromisoformat, required=True)
    parser.add_argument("--snapshot-base", type=Path, help="Use staged shared files instead of repo copies")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    checked = args.checked.isoformat()
    sys.dont_write_bytecode = True
    spec = spec_from_file_location("atlas_x_activity", args.repo / "tools/build-state-x-activity.py")
    scanner = module_from_spec(spec)
    spec.loader.exec_module(scanner)
    base = args.repo / "state-directory"
    shared = args.snapshot_base or base
    roster = json.loads((base / "mn.json").read_text())
    source = json.loads((shared / "official-x-sources.json").read_text())
    snapshot = json.loads((shared / "x-activity.json").read_text())
    people = {person["name"]: person for person in roster["people"] if person["chamber"] == "lower"}
    global_accounts = scanner.roster_accounts(base)
    window_start = date.fromisoformat(snapshot["window_start"])
    window_end = date.fromisoformat(snapshot["window_end"])
    lower = int(datetime.combine(window_start, time.min, scanner.EASTERN).timestamp() * 1000)
    upper = int(datetime.combine(window_end + timedelta(days=1), time.min, scanner.EASTERN).timestamp() * 1000)
    observed = 0
    for name, (handle, origin) in NEWSLETTERS.items():
        member = people[name]
        identity = member["id"]
        slug = handle.lower()
        newsletter = args.newsletters / (name.replace(" ", "-").lower() + ".html")
        if not re.search(rf'https?://(?:www\.)?(?:twitter\.com|x\.com)/{re.escape(slug)}(?=[^a-z0-9_]|$)',
                         unquote(newsletter.read_text()), re.I):
            raise ValueError(f"The archived legislative newsletter does not confirm {handle}")
        if any(member_id != identity for _, member_id in global_accounts.get(slug, {})):
            raise ValueError(f"Handle already attributed to another member: {handle}")
        old = snapshot["accounts"].get(slug)
        if old and old.get("member_id") not in (None, identity):
            raise ValueError(f"Cannot replace unrelated X observation: {handle}")
        evidence = {"handle": handle, "origin": origin, "source_checked_at": checked}
        accounts = {item["handle"].lower(): item for item in member.get("x", [])}
        accounts[slug] = evidence
        member["x"] = list(accounts.values())
        source["states"].setdefault("mn", {})[identity] = [evidence]
        path = args.x_cache / (slug + ".html")
        if path.is_file():
            result = scanner.assess(path.read_text(errors="replace"), slug, name, lower, upper)
        elif path.with_suffix(".error").is_file():
            result = {"status": "unavailable"}
        else:
            raise ValueError(f"Missing public X request result for {handle}")
        observed += "latest_post_url" in result
        snapshot["accounts"][slug] = {**result, "member_id": identity, "checked_at": checked}
    source.setdefault("state_checked_at", {})["mn"] = checked
    snapshot.setdefault("reviewed_at_by_state", {})["mn"] = checked
    snapshot["accounts"] = dict(sorted(snapshot["accounts"].items()))
    args.output.mkdir(parents=True, exist_ok=True)
    write_json(args.output / "mn.json", roster, compact=True)
    write_json(args.output / "official-x-sources.json", source)
    write_json(args.output / "x-activity.json", snapshot)
    print(f"Minnesota: {len(NEWSLETTERS)} legislative sources, {observed} original post links observed")


if __name__ == "__main__":
    main()
