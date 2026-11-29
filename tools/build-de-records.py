"""Build Delaware's dated record from official BillDetail and RollCall JSON responses.

Input directory: de-list-<legislation id>.json from the POST endpoint
/json/BillDetail/GetVotingReportsByLegislationId?legislationId=<id> and
de-vote-<roll call id>.json from POST /json/RollCall/GetRollCallVoteByRollCallId
with form field rollCallId. These are public read endpoints used by BillDetail.
"""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://legis.delaware.gov"
NOTICE = SITE + "/docs/default-source/default-document-library/153rdgaconstamendtextfinal.pdf"
CHECKED_AT = "2026-11-28"
BILLS = {
    "142098": ("SS 1 for SB 2", "Early in-person voting"),
    "142099": ("SS 1 for SB 3", "Absentee voting without an excuse"),
    "142449": ("SS 2 for SB 100", "Constitutional right to marry"),
    "143003": ("SB 264", "Filling a vacancy in the office of lieutenant governor"),
    "142530": ("HS 1 for HB 35", "Constitutional prohibition of the death penalty"),
    "142224": ("HB 180", "Voting qualifications"),
    "143542": ("HS 1 for HB 320", "Technical corrections to the Delaware Constitution"),
    "143349": ("HB 430", "Voting eligibility for natural persons"),
    "142905": ("HB 308", "Public Service Commission"),
    "143161": ("SB 22", "Mental health and substance use coverage"),
    "143050": ("HB 350", "Reporting on Delaware's pregnant and parenting students"),
}
FIRST_LEGS = set(list(BILLS)[:8])
HOUSE_NAMES = {
    "D. Short": "Danny Short",
    "Jones Giltner": "Valerie Giltner",
    "K. Johnson": "Kendra Johnson",
    "K. Williams": "Kim Williams",
    "Kamela Smith": "Kam Smith",
    "Michael Smith": "Mike Smith",
    "Ross Levin": "Melanie Ross Levin",
    "S. Moore": "Rae Moore",
}
TALLY_KEYS = {
    "Y": ("Yea", "Yes", "Yes"),
    "N": ("Nay", "No", "No"),
    "X": ("Not voting", "NotVoting", "NotVoting"),
    "A": ("Absent", "Absent", "Absent"),
    "C": ("Conflict", "Conflict", "Conflict"),
    "V": ("Vacant", "Vacant", "Vacant"),
}


def build(inputs):
    people = json.loads((ROOT / "state-directory/de.json").read_text())["people"]
    index = {(p["chamber"], p["name"].split()[-1]): p["id"] for p in people}
    full_names = {p["name"]: p["id"] for p in people}
    bills, votes = [], []
    for legislation_id, (bill, topic) in BILLS.items():
        source = f"{SITE}/BillDetail/{legislation_id}"
        reports = json.loads((inputs / f"de-list-{legislation_id}.json").read_text())["Data"]
        for report in reports:
            if report["RollCallResultTypeName"] != "Passed" or report["YesTotal"] is None:
                continue
            roll_id = report["RollCallId"]
            model = json.loads((inputs / f"de-vote-{roll_id}.json").read_text())["Model"]
            names = model["AssemblyMemberVotes"]
            date = datetime.strptime(model["TakenAtDateTime"].split()[0], "%m/%d/%y").date().isoformat()
            chamber = {"House": "lower", "Senate": "upper"}[model["ChamberName"]]
            assert report["ChamberName"] == model["ChamberName"] and roll_id == model["RollCallId"]
            counts = Counter(member["SelectVoteTypeCode"] for member in names)
            assert counts.keys() <= TALLY_KEYS.keys()
            for code, (_, report_key, model_key) in TALLY_KEYS.items():
                model_count_key = model_key + ("Vote" if code in {"Y", "N", "A", "C", "V"} else "") + "Count"
                tally = report[report_key + "Total"] or 0
                assert tally == (model[model_count_key] or 0), (roll_id, code)
                # An unfilled seat can be in the published total without a named row.
                if code != "V" or counts[code]:
                    assert counts[code] == tally, (roll_id, code)
            choices = {}
            for member in names:
                name, code = member["ShortName"], member["SelectVoteTypeCode"]
                if code == "V":
                    continue
                identity = full_names[HOUSE_NAMES[name]] if chamber == "lower" and name in HOUSE_NAMES else index[chamber, name]
                assert identity not in choices
                choices[identity] = TALLY_KEYS[code][0]
            votes.append({
                "id": f"de-{roll_id}", "bill": bill,
                "title": f"{model['LegislationDisplayName']} · {topic} · Floor passage",
                "date": date, "chamber": chamber,
                "url": f"{SITE}/json/RollCallController/GenerateRollCallPdf?rollCallId={roll_id}&chamberId={report['ChamberId']}",
                "bill_url": source, "choices": choices,
            })
        if legislation_id in FIRST_LEGS:
            latest = max(vote["date"] for vote in votes if vote["bill"] == bill)
            bills.append({
                "id": bill, "title": topic, "action_date": latest, "url": source, "source_url": NOTICE,
                "status": "First leg passed in the 153rd General Assembly. Watch for second passage in the 154th General Assembly.",
            })
    bills.append({
        "id": "SB 355", "title": "Freedom of Information Act revisions", "action_date": "2026-10-05",
        "url": f"{SITE}/BillDetail/143694",
        "status": "Introduced and assigned to the Senate Executive Committee in the 153rd General Assembly, which has ended. The sponsors stated that they intend to consider a revised filing in the 154th General Assembly.",
    })
    return {
        "checked_at": CHECKED_AT,
        "bills": sorted(bills, key=lambda bill: bill["action_date"], reverse=True),
        "votes": sorted(votes, key=lambda vote: (vote["date"], vote["id"]), reverse=True),
        "sources": [
            {"label": "Delaware General Assembly calendar and current bill search", "url": SITE + "/"},
            {"label": "Constitutional amendments requiring second passage", "url": NOTICE},
            {"label": "Official House roll calls", "url": SITE + "/Chambers/House/RollCall"},
            {"label": "Official Senate roll calls", "url": SITE + "/Chambers/Senate/RollCall"},
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    args = parser.parse_args()
    records = build(args.inputs)
    output = ROOT / "state-directory/de-records.json"
    output.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(records['bills'])} bills, {len(records['votes'])} roll calls, {sum(len(v['choices']) for v in records['votes'])} matched member votes")
