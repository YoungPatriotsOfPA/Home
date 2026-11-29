#!/usr/bin/env python3
"""Build PNW state voting data from cached official roll calls, bill histories, and rosters."""

import argparse
from collections import Counter, defaultdict
from datetime import date
import html
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

CHAMBER = {"House": "lower", "Senate": "upper", "H": "lower", "S": "upper"}
WA_API = "https://wslwebservices.leg.wa.gov/legislationservice.asmx"
WA_DIRECTORY = "https://leg.wa.gov/legislators/?activeView=MemberList"
OR_OLIS = "https://olis.oregonlegislature.gov/liz/2026R1"
WA_TITLES = {
    "1170": "AI-generated content notices",
    "2225": "AI companion chatbots",
    "2266": "Supportive and emergency housing",
    "2269": "Middle housing in unincorporated areas",
    "2355": "Domestic worker protections",
    "6003": "Supplemental capital budget",
    "6027": "Affordable housing funding",
    "6346": "Tax on high incomes",
    "6355": "Electric transmission planning",
}
OR_TITLES = {
    "HB4007": "Transportation and electric mobility provisions",
    "HB4024": "Speculative ticket sales",
    "HB4036": "Affordable housing preservation",
    "HB4084": "Enterprise zones and data centers",
    "HB4128": "Sales of single-family homes",
    "HB4145": "Firearm transfer and magazine provisions",
    "SB1502": "Campaign finance proposal for 2027",
    "SB1513": "Real estate team naming rules",
    "SB1521": "Local affordable housing development requirements",
    "SB1546": "AI companion disclosures",
    "SB1576": "Housing accessibility standards",
    "SB1587": "Public agencies and data brokers",
}
WA_ALIASES = {
    "Jessica Bateman": "Jess Bateman",
    "Deborah Krishnadasan": "Deb Krishnadasan",
    "Joshua Penner": "Josh Penner",
    "Monica Jurado Stonier": "Monica Stonier",
    "David Stuebe": "Dave Stuebe",
}
OR_ALIASES = {
    "Shelly Boshart Davis": "Shelly Davis",
    "Jeffrey Helfrich": "Jeff Helfrich",
    "Emerson Levy": "Em Levy",
    "E. Werner Reschke": "Werner Reschke",
    "Gregory Smith": "Greg Smith",
    "James Manning Jr.": "James Manning",
    "David Brock Smith": "David Smith",
    "Vikki Breese-Iverson": "Vikki Breese Iverson",
}


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def people(root, state):
    return {(row["name"], row["chamber"], row["district"]): row["id"]
            for row in json.loads((root / "state-directory" / f"{state}.json").read_text())["people"]}


def washington(cache, root, checked_at):
    roster = people(root, "wa")
    live_directory = (cache / "wa-directory.html").read_text()
    member_code = r'<tr id="member-(\d+)" data-id="member-\d+" data-name="([^"]+)" data-chamber="([^"]+)" data-district="([^"]+)"'
    wa_members = re.findall(member_code, live_directory)
    # The official district 16 member page identifies Rude by this same member ID.
    # He did not appear in the captured member-list response.
    if all(member_id != "20837" for member_id, *_ in wa_members):
        wa_members.append(("20837", "Skyler Rude", "House of Representatives", "16"))
    crosswalk = {}
    for member_id, raw_name, chamber, district in wa_members:
        name = html.unescape(raw_name)
        chamber = CHAMBER[chamber.replace(" of Representatives", "")]
        member = roster.get((WA_ALIASES.get(name, name), chamber, district))
        if member:
            crosswalk[(chamber, member_id)] = member
    bills, votes = [], []
    for bill, title in WA_TITLES.items():
        source = f"{WA_API}/GetCurrentStatus?biennium=2025-26&billNumber={bill}"
        status = ET.parse(cache / f"wa-GetCurrentStatus-{bill}.xml").getroot()
        chapter_match = re.fullmatch(r"C\s+(\d+)\s+L\s+26", status.findtext("{*}Status").strip())
        if not chapter_match:
            raise ValueError(f"Unexpected status for WA bill {bill}")
        history = status.findtext("{*}HistoryLine").removesuffix(".")
        chapter = chapter_match[1]
        bill_url = f"https://app.leg.wa.gov/BillSummary/?BillNumber={bill}&Year=2026"
        enacted_version = status.findtext("{*}BillId")
        bill_id = ("HB " if bill[0] in "12" else "SB ") + bill
        status_text = f"Enacted as Chapter {chapter}, Laws of 2026. {history}."
        if "*" in history:
            status_text = f"Enacted as Chapter {chapter}, Laws of 2026. {history.replace('*', '')}; some provisions have other dates. See the session law."
        bills.append({
            "id": bill_id,
            "title": title,
            "status": status_text,
            "action_date": status.findtext("{*}ActionDate")[:10],
            "url": bill_url,
            "source_url": source,
        })
        roll_url = f"https://app.leg.wa.gov/bi/RollCallsOnABill/RollCall?biennium=2025-26&billNumber={bill}&initiative=False"
        for roll in ET.parse(cache / f"wa-GetRollCalls-{bill}.xml").getroot():
            motion = roll.findtext("{*}Motion")
            vote_date = roll.findtext("{*}VoteDate")[:10]
            if not vote_date.startswith("2026-") or "passage" not in motion.lower():
                continue
            chamber = CHAMBER[roll.findtext("{*}Agency")]
            sequence = roll.findtext("{*}SequenceNumber")
            official = roll.find("{*}Votes")
            raw_votes = [(v.findtext("{*}MemberId"), v.findtext("{*}VOte")) for v in official]
            tallies = Counter(choice for _, choice in raw_votes)
            if len(set(i for i, _ in raw_votes)) != len(raw_votes) or any(
                tallies[kind] != int(roll.findtext(f"{{*}}{kind}Votes/{{*}}Count"))
                for kind in ("Yea", "Nay", "Absent", "Excused")
            ):
                raise ValueError(f"Washington vote tally mismatch: {bill}, {sequence}")
            choices = {crosswalk[(chamber, i)]: choice for i, choice in raw_votes if (chamber, i) in crosswalk}
            version = roll.findtext("{*}BillId") or enacted_version
            votes.append({
                "id": f"{bill}-{'H' if chamber == 'lower' else 'S'}-{vote_date}-{sequence}",
                "title": f"{version} · {title} · {motion}",
                "date": vote_date,
                "chamber": chamber,
                "url": roll_url,
                "bill_url": bill_url,
                "choices": choices,
                "official_counts": dict(tallies),
            })
    return {
        "checked_at": checked_at,
        "bill_note": "The 2026 Washington session ended March 12. Watch these enacted measures for implementation, including three with future effective dates. The Legislature lists December 7 as the 2027 prefiling start.",
        "bills": sorted(bills, key=lambda row: (row["id"] not in ("HB 1170", "HB 2225", "HB 2355"), row["id"])),
        "votes": sorted(votes, key=lambda row: (row["date"], row["id"]), reverse=True),
        "sources": [
            {"label": "Washington Legislature bill summaries", "url": "https://app.leg.wa.gov/billsummary/"},
            {"label": "Washington Legislature roll calls by bill", "url": "https://app.leg.wa.gov/bi/rollcallsonabill"},
            {"label": "Washington legislative web services", "url": "https://wslwebservices.leg.wa.gov/"},
            {"label": "Washington current member directory", "url": WA_DIRECTORY},
            {"label": "Representative Skyler Rude official member record", "url": "https://leg.wa.gov/legislators/member/20837"},
            {"label": "Latest session and prefiling dates", "url": "https://leg.wa.gov/bills-meetings-and-session/session/session-documents/latest-session-documents/"},
        ],
    }


def oregon(cache, root, checked_at):
    roster = people(root, "or")
    legislators = json.loads((cache / "or-data-Legislators.json").read_text())
    crosswalk = {}
    for member in legislators:
        code = member["LegislatorCode"]
        name = member["FirstName"] + " " + member["LastName"]
        chamber = CHAMBER[member["Chamber"]]
        match = roster.get((OR_ALIASES.get(name, name), chamber, member["DistrictNumber"]))
        if match:
            crosswalk[(chamber, code)] = match
    bills, votes = [], []
    for bill, title in OR_TITLES.items():
        measure, = json.loads((cache / f"or-data-Measures-{bill}.json").read_text())
        bill_url = f"{OR_OLIS}/Measures/Overview/{bill}"
        history_url = f"{OR_OLIS}/Measures/Overview/GetHistory/{bill}"
        raw = (cache / f"or-{bill}.html").read_text()
        history_text = text(raw)
        signed = re.search(r"(\d{1,2})-(\d{1,2})\s*\([HS]\)\s*Governor signed", history_text)
        if not signed or not measure["ChapterNumber"]:
            raise ValueError(f"Could not confirm signed bill and chapter: {bill}")
        action_date = date(2026, int(signed[1]), int(signed[2])).isoformat()
        effective = date.fromisoformat(measure["EffectiveDate"][:10])
        extra = {
            "SB1502": " Watch the Secretary of State’s recommendations for the 2027 session.",
            "SB1513": " The bill delays affected team-name requirements until July 1, 2027.",
            "HB4007": " The enrolled text makes specified sections operative January 1, 2027.",
            "HB4145": " The law moves the application of listed Ballot Measure 114 provisions to January 1, 2028.",
        }.get(bill, "")
        bills.append({
            "id": f"{bill[:2]} {bill[2:]}",
            "title": title,
            "status": f"Enacted as Chapter {measure['ChapterNumber']}, 2026 Oregon Laws. Effective {effective.strftime('%B %d, %Y').replace(' 0', ' ')}.{extra}",
            "action_date": action_date,
            "url": bill_url,
            "source_url": history_url,
        })
        summaries = {}
        for event in re.findall(r"<tr[^>]*>(.*?)</tr>", raw, flags=re.S):
            marker = re.search(r'href="#measureVotes-(\d+)"', event)
            if marker:
                summaries[int(marker[1])] = text(event.split("href=\"#measureVotes-")[0])
        groups = defaultdict(list)
        for row in json.loads((cache / f"or-data-MeasureVotes-{bill}.json").read_text()):
            groups[row["MeasureHistoryId"]].append(row)
        for history_id, official in groups.items():
            roll = official[0]
            action = text(roll["ActionText"])
            if "passed" not in action.lower():
                continue
            chamber = CHAMBER[roll["Chamber"]]
            choice_labels = {"Aye": "Yea", "Nay": "Nay", "Excused": "Excused", "Absent": "Absent", "Excused for Business": "Excused for Business"}
            raw_votes = [(v["VoteName"], v["Vote"]) for v in official]
            tallies = Counter(choice for _, choice in raw_votes)
            summary = summaries[history_id]
            for raw_choice, label in {"Aye": "Ayes", "Nay": "Nays", "Excused": "Excused", "Absent": "Absent", "Excused for Business": "Excused for Business of the (?:House|Senate)"}.items():
                recorded = re.search(rf"{label},\s*(\d+)", summary)
                if (int(recorded[1]) if recorded else 0) != tallies[raw_choice]:
                    raise ValueError(f"Oregon tally mismatch for {bill}, {history_id}, {raw_choice}: {summary!r}, {tallies}")
            if len({code for code, _ in raw_votes}) != len(raw_votes):
                raise ValueError(f"Duplicate voter: {bill}, {history_id}")
            choices = {crosswalk[(chamber, code)]: choice_labels[choice] for code, choice in raw_votes if (chamber, code) in crosswalk}
            votes.append({
                "id": str(history_id),
                "title": f"{bill[:2]} {bill[2:]} · {title} · {action}",
                "date": roll["ActionDate"][:10],
                "chamber": chamber,
                "url": f"{history_url}#measureVotes-{history_id}",
                "bill_url": bill_url,
                "choices": choices,
                "official_counts": {choice_labels[k]: v for k, v in tallies.items()},
            })
    return {
        "checked_at": checked_at,
        "bill_note": "The 2026 Oregon regular session has ended. Follow these enacted measures for rulemaking and implementation, including several with 2027 or 2028 provisions.",
        "bills": bills,
        "votes": sorted(votes, key=lambda row: (row["date"], row["id"]), reverse=True),
        "sources": [
            {"label": "Oregon Legislative Information System, 2026 governor-signed measures", "url": f"{OR_OLIS}/Measures/GovernorSignedBills"},
            {"label": "Oregon Legislature open legislative data", "url": "https://www.oregonlegislature.gov/citizen_engagement/Pages/data.aspx"},
            {"label": "Oregon measure and voting record guide", "url": "https://www.oregonlegislature.gov/citizen_engagement/Pages/Find-a-Bill.aspx"},
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--checked", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    for code, builder in [("wa", washington), ("or", oregon)]:
        result = builder(args.cache, args.repo, args.checked.isoformat())
        vote_ids = [v["id"] for v in result["votes"]]
        if len(set(vote_ids)) != len(vote_ids):
            raise ValueError(f"Duplicate {code} vote ID")
        if not result["bills"] or len({v["chamber"] for v in result["votes"]}) != 2:
            raise ValueError(f"Incomplete snapshot for {code}")
        print(code, f"{len(result['bills'])} bills,", f"{len(vote_ids)} votes,",
              f"{sum(len(v['choices']) for v in result['votes'])} matches / "
              f"{sum(sum(v['official_counts'].values()) for v in result['votes'])} source events")
        (args.out / f"{code}-records.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
