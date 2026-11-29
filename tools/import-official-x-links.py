#!/usr/bin/env python3
"""Merge sourced lawmaker handles and check observations in public X preview files."""

import argparse
from datetime import date, datetime, time, timedelta
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit


def load(path):
    return json.loads(path.read_text())


def save(path, data, *, compact=False):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=None if compact else 2,
                               separators=(",", ":") if compact else None) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--seed", type=Path, required=True, help="Source records by state and member ID")
    parser.add_argument("--x-cache", type=Path, required=True)
    parser.add_argument("--snapshot-base", type=Path, help="Read shared snapshots from a staged directory")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    spec = spec_from_file_location("atlas_x_activity", args.repo / "tools/build-state-x-activity.py")
    scanner = module_from_spec(spec)
    spec.loader.exec_module(scanner)
    base = args.repo / "state-directory"
    shared = args.snapshot_base or base
    seed = load(args.seed)
    checked = date.fromisoformat(seed["checked_at"]).isoformat()
    source = load(shared / "official-x-sources.json")
    snapshot = load(shared / "x-activity.json")
    owners = {handle: {person_id for _, person_id in names}
              for handle, names in scanner.roster_accounts(base).items()}
    for handle, activity in snapshot["accounts"].items():
        if member_id := activity.get("member_id"):
            owners.setdefault(handle, set()).add(member_id)
    lower = int(datetime.combine(date.fromisoformat(snapshot["window_start"]),
                                time.min, scanner.EASTERN).timestamp() * 1000)
    upper = int(datetime.combine(date.fromisoformat(snapshot["window_end"]) + timedelta(days=1),
                                time.min, scanner.EASTERN).timestamp() * 1000)
    rosters = {}
    for state, additions in seed["states"].items():
        if len(state) != 2 or not state.isascii() or not state.isalpha() or state != state.lower() or state == "pa":
            raise ValueError(f"Unexpected state: {state}")
        staged = shared / (state + ".json")
        roster = rosters[state] = load(staged if staged.is_file() else base / staged.name)
        people = {person["id"]: person for person in roster["people"]}
        evidence = source["states"].setdefault(state, {})
        found = 0
        reviewed = 0
        for member_id, links in additions.items():
            member = people[member_id]
            official = {entry["handle"].lower(): entry for entry in evidence.get(member_id, [])}
            all_links = {entry["handle"].lower(): entry for entry in member.get("x", [])}
            for link in links:
                handle = link["handle"].lower()
                origin = urlsplit(link["origin"])
                if not scanner.HANDLE.fullmatch(handle) or origin.scheme != "https" or not origin.hostname:
                    raise ValueError(f"Invalid handle or source URL: {link}")
                if owners.setdefault(handle, set()) - {member_id}:
                    raise ValueError(f"Handle already attributed to another member: {handle}")
                owners[handle].add(member_id)
                entry = {"handle": link["handle"], "origin": link["origin"], "source_checked_at": checked}
                official[handle] = all_links[handle] = entry
                preview = args.x_cache / (handle + ".html")
                if preview.is_file():
                    result = scanner.assess(preview.read_text(errors="replace"), handle, member["name"], lower, upper)
                elif preview.with_suffix(".error").is_file():
                    result = {"status": "unavailable"}
                else:
                    raise ValueError(f"Missing public X request result for {handle}")
                reviewed += 1
                prior = snapshot["accounts"].get(handle) or {}
                prior_date, new_date = prior.get("latest_post_at"), result.get("latest_post_at")
                if "count" not in prior and not (prior_date and (not new_date or prior_date > new_date)):
                    snapshot["accounts"][handle] = {**result, "member_id": member_id, "checked_at": checked}
                found += bool(snapshot["accounts"][handle].get("latest_post_url"))
            member["x"] = list(all_links.values())
            evidence[member_id] = list(official.values())
        source.setdefault("state_checked_at", {})[state] = checked
        snapshot.setdefault("reviewed_at_by_state", {})[state] = checked
        print(f"{state.upper()}: {reviewed} sourced X links reviewed, {found} original post links observed")
    args.output.mkdir(parents=True, exist_ok=True)
    for state, roster in rosters.items():
        save(args.output / (state + ".json"), roster, compact=True)
    save(args.output / "official-x-sources.json", source)
    snapshot["accounts"] = dict(sorted(snapshot["accounts"].items()))
    save(args.output / "x-activity.json", snapshot)


if __name__ == "__main__":
    main()
