#!/usr/bin/env python3
"""Check a dated 30-day snapshot against downloaded public X profile HTML."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import unicodedata
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HANDLE = re.compile(r"[a-z0-9_]{1,15}")
SSR_RESULT = re.compile(r'kind:"Result\.Ok",value:("(?:[^"\\]|\\.)*")')
SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
EASTERN = ZoneInfo("America/New_York")


def roster_accounts(directory):
    accounts = defaultdict(dict)
    for path in sorted(directory.glob("[a-z][a-z].json")):
        if path.stem == "pa":
            continue
        for person in json.loads(path.read_text())["people"]:
            for account in person.get("x", []):
                handle = account["handle"].lower()
                if HANDLE.fullmatch(handle):
                    accounts[handle][(path.stem, person["id"])] = person["name"]
    return accounts


def words(text):
    text = unicodedata.normalize("NFKD", text)
    text = "".join(letter for letter in text if not unicodedata.combining(letter))
    return re.findall(r"[a-z]+", text.lower().replace("’", "").replace("'", ""))


def same_name(expected, actual):
    parts = [word for word in words(expected) if word not in SUFFIXES]
    actual_words = set(words(actual))
    return len(parts) >= 2 and parts[0] in actual_words and parts[-1] in actual_words


def profile_payloads(html):
    for match in SSR_RESULT.finditer(html):
        try:
            data = json.loads(json.loads(match[1]))
            result = data.get("data", {}).get("user_result_by_screen_name", {}).get("result")
            if isinstance(result, dict) and result.get("id"):
                yield result
        except (AttributeError, json.JSONDecodeError, TypeError):
            continue


def observed_posts(timeline, owner_id):
    """Read individually attributable posts from the public preview."""
    posts = []
    for instruction in timeline.get("instructions", []):
        for entry in instruction.get("entries", []):
            content = entry.get("content", {})
            if content.get("__typename") == "TimelineTimelineCursor":
                continue
            if content.get("__typename") != "TimelineTimelineItem":
                continue
            item = content.get("content", {})
            post = item.get("tweet_results", {}).get("result", {})
            if post.get("__typename") == "TweetWithVisibilityResults":
                post = post.get("tweet", {})
            author = post.get("core", {}).get("user_results", {}).get("result", {})
            post_id = post.get("rest_id")
            timestamp = post.get("details", {}).get("created_at_ms")
            legacy = post.get("legacy", {})
            if (
                item.get("__typename") != "TimelineTweet"
                or post.get("__typename") != "Tweet"
                or not isinstance(post_id, str)
                or not post_id.isdecimal()
                or not isinstance(timestamp, int)
                or entry.get("entry_id") != f"tweet-{post_id}"
                or author.get("id") != owner_id
            ):
                continue
            if any(
                key in source for source in (post, legacy, post.get("details", {}))
                for key in ("in_reply_to_status_id_str", "in_reply_to_status_id", "retweeted_status_result", "retweeted_status_results")
            ):
                continue
            if post.get("details", {}).get("full_text", "").startswith("RT @"):
                continue
            posts.append((timestamp, post_id))
    return posts


def utc_iso(timestamp):
    return datetime.fromtimestamp(timestamp / 1000, timezone.utc).isoformat().replace("+00:00", "Z")


def assess(html, handle, name, lower, upper):
    payloads = list(profile_payloads(html))
    profile = next((record for record in payloads if record.get("core", {}).get("name")), None)
    if profile is None:
        return {"status": "unavailable"}

    core = profile["core"]
    if (
        core.get("screen_name", "").lower() != handle
        or not same_name(name, core["name"])
        or profile.get("parody_commentary_fan_label", "None") not in ("None", None)
    ):
        return {"status": "identity_unverified"}

    result = {"status": "window_unverified", "profile_name": core["name"]}
    avatar = profile.get("avatar", {}).get("image_url", "")
    if avatar.startswith("https://pbs.twimg.com/profile_images/"):
        result["avatar_url"] = avatar
    if profile.get("privacy", {}).get("protected"):
        result["status"] = "protected"
        return result

    owner = next((record for record in payloads if (
        record["id"] == profile["id"] and "profile_user_originals_timeline" in record
    )), {})
    timeline = owner.get("profile_user_originals_timeline", {}).get("timeline", {})
    if timeline.get("id") != "ProfileOriginalsProduct-Timeline":
        return result

    posts = observed_posts(timeline, profile["id"])
    in_window = {post_id: timestamp for timestamp, post_id in posts if lower <= timestamp < upper}
    if in_window:
        post_id, timestamp = max(in_window.items(), key=lambda post: post[1])
        result.update(
            latest_post_url=f"https://x.com/{core['screen_name']}/status/{post_id}",
            latest_post_at=utc_iso(timestamp),
        )

    return result


def fetch_profile(handle, path):
    if path.exists() or path.with_suffix(".error").exists():
        return
    reply = subprocess.run(
        ["curl", "-fsSL", "--max-time", "12", f"https://x.com/{handle}"],
        capture_output=True,
        check=False,
    )
    if reply.returncode == 0:
        path.write_bytes(reply.stdout)
    else:
        path.with_suffix(".error").write_bytes(reply.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path, help="directory of downloaded <handle>.html files")
    parser.add_argument("--window-end", type=date.fromisoformat, required=True, help="last calendar date, Eastern time")
    parser.add_argument("--fetch", action="store_true", help="download uncached public profile pages")
    parser.add_argument("--output", type=Path, default=ROOT / "state-directory/x-activity.json")
    args = parser.parse_args()
    start = args.window_end - timedelta(days=29)
    lower = int(datetime.combine(start, time.min, EASTERN).timestamp() * 1000)
    upper = int(datetime.combine(args.window_end + timedelta(days=1), time.min, EASTERN).timestamp() * 1000)
    accounts = roster_accounts(ROOT / "state-directory")
    args.cache.mkdir(parents=True, exist_ok=True)
    if args.fetch:
        with ThreadPoolExecutor(max_workers=6) as pool:
            for _ in pool.map(lambda handle: fetch_profile(handle, args.cache / f"{handle}.html"), accounts):
                pass

    results = {}
    for handle, names in sorted(accounts.items()):
        path = args.cache / f"{handle}.html"
        if len(names) != 1:
            results[handle] = {"status": "identity_unverified"}
        elif path.is_file():
            (_, member_id), name = next(iter(names.items()))
            results[handle] = {
                **assess(path.read_text(errors="replace"), handle, name, lower, upper),
                "member_id": member_id,
            }
        elif path.with_suffix(".error").is_file():
            results[handle] = {"status": "unavailable", "member_id": next(iter(names))[1]}

    snapshot = {
        "window_start": start.isoformat(),
        "window_end": args.window_end.isoformat(),
        "checked_at": args.window_end.isoformat(),
        "timezone": "America/New_York",
        "source": "https://x.com/",
        "method": (
            "Public X original-post previews can skip posts even when they contain older entries. "
            "An observed post confirms that the matched account posted in the window. "
            "The preview does not establish the latest actual post, a complete count, or inactivity."
        ),
        "accounts": results,
    }
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(results)}/{len(accounts)} account results; "
          f"{sum('latest_post_url' in account for account in results.values())} recent post links")


if __name__ == "__main__":
    main()
