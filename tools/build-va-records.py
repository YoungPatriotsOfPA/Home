"""Build Virginia records from the official LIS CSVs, without redistributing them."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlparse

BASE = "https://lis.virginia.gov/"
WATCHLIST = {
    "SB863": "Background checks for school, childcare, and youth organization personnel",
    "SB862": "Transmission line construction and grid enhancing technology",
    "SB860": "Virtual currency fraud investigations and recovery",
    "SB858": "Repeal of Virginia’s right to work provisions",
    "SB857": "School enrollment and assessments for children in foster care",
    "SB855": "Sales taxes on groceries and essential hygiene products",
    "SB854": "Temporary suspension of state fuel taxes",
    "SB851": "Nondiscrimination and integration for people with disabilities",
    "SB849": "Income tax bracket above $1 million",
    "SB843": "Data center permitting and moratorium",
}
TITLES = {
    "HB1": "Minimum wage increases",
    "HB2": "Energy efficiency upgrades",
    "HB28": "Periodic voter registration reviews",
    "HB30": "Biennial budget",
    "HB175": "Property tax exemption for surviving military spouses",
    "HB263": "Certified school library specialists",
    "HB561": "Impaired driving and ignition interlocks",
    "SB2": "Paid family and medical leave insurance",
    "SB88": "Population counts for reapportionment",
    "SB310": "State Corporation Commission proceeding deadlines",
    "SB491": "Access to public elementary and secondary education",
    "SB717": "Transit-oriented housing overlay districts",
}
VOTES = {
    "20261": (
        "2619916", "SV899", "2619841", "SV680", "SV1590", "26110205",
        "26110043", "SV492", "26110999", "26111191", "SV1410",
        "SV465", "26110696", "26111201", "SV1364", "SV1177",
        "26110598", "SV237",
    ),
    "20262": ("26211488", "SV39"),
}
# Open States has an old House profile URL for these current senators.
CURRENT_SENATE_IDS = {
    "Angelia Graves": "S0130", "Danica Roem": "S0126",
    "Kannan Srinivasan": "S0133", "Mike Jones": "S0134",
    "Elizabeth Bennett-Parker": "S0135",
}


def csv_rows(path, as_dict=False):
    with path.open(encoding="cp1252", newline="") as stream:
        return list((csv.DictReader if as_dict else csv.reader)(stream))


def date(text):
    return datetime.strptime(text, "%m/%d/%Y").date().isoformat()


def patron_map(roster, members):
    result = {}
    for person in roster:
        chamber = "H" if person["chamber"] == "lower" else "S"
        ref = parse_qs(urlparse(person["profile"]).query).get("id", [urlparse(person["profile"]).path.split("/")[-1]])[0]
        prefix, number = re.fullmatch(r"([HS])(\d+)", ref).groups()
        patron = CURRENT_SENATE_IDS.get(person["name"], prefix + number.zfill(4))
        assert patron[0] == chamber, (person["name"], patron)
        assert patron in members and patron not in result, (person["name"], patron)
        result[patron] = person["id"]
    return result


def make_votes(folder, roster):
    members = {
        row["MBR_MBRNO"]: row["MBR_NAME"].strip()
        for session in (*VOTES, "20271")
        for row in csv_rows(folder / f"{session}-Members.csv", as_dict=True)
    }
    ids = patron_map(roster, members)
    records = []
    missed = Counter()
    official_votes = 0
    for session, selected in VOTES.items():
        history = [h for h in csv_rows(folder / f"{session}-HISTORY", as_dict=True) if h["History_refid"] in selected]
        rows = {r[0]: r[1:] for r in csv_rows(folder / f"{session}-VOTE") if len(r) > 1 and r[0] in selected}
        assert set(rows) == set(selected), session
        assert sorted(h["History_refid"] for h in history) == sorted(selected), session
        for vote in history:
            ref = vote["History_refid"]
            bill = vote["Bill_id"]
            raw = vote["History_description"]
            assert raw[:2] in ("H ", "S "), (session, raw)
            body = "lower" if raw.startswith("H ") else "upper"
            counts = re.search(r"\((\d+)-Y (\d+)-N (\d+)-A\)", raw)
            choices = dict(zip(rows[ref][0::2], rows[ref][1::2]))
            assert len(rows[ref]) == 2 * len(choices), (session, ref)
            tally = Counter(choices.values())
            assert tuple(tally[key] for key in "YNA") == tuple(map(int, counts.groups())), (session, ref)
            assert all(pid[0] == raw[0] and pid in members for pid in choices), (session, ref)
            official_votes += tally["Y"] + tally["N"] + tally["A"]
            mapped = {}
            for pid, value in choices.items():
                if value not in "YNA":
                    continue
                if pid not in ids:
                    missed[members[pid]] += 1
                    continue
                mapped[ids[pid]] = {"Y": "Yea", "N": "Nay", "A": "Abstain"}[value]
            motion = raw[2:counts.start()].strip()
            records.append({
                "id": f"va-{session}-{ref}",
                "title": f"{bill} · {TITLES[bill]} · {motion}",
                "chamber": body,
                "date": date(vote["History_date"]),
                "url": f"{BASE}vote-details/{bill}/{session}/{ref}",
                "bill_url": f"{BASE}bill-details/{session}/{bill}",
                "choices": mapped,
            })
    records.sort(key=lambda vote: (vote["date"], vote["id"]), reverse=True)
    print(f"{len(records)} votes, {sum(len(v['choices']) for v in records)} of {official_votes} choices matched")
    print("Historical choices excluded from current-roster mappings:", missed)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Directory containing the official session CSVs")
    parser.add_argument("roster", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checked-at", default="2026-11-29")
    args = parser.parse_args()
    people = json.loads(args.roster.read_text())["people"]
    rows = {row["Bill_id"]: row for row in csv_rows(args.input / "20271-BILLS", as_dict=True)}
    bills = []
    for number, title in WATCHLIST.items():
        bill = rows[number]
        committee = bill["Last_senate_action"]
        assert committee.startswith("Referred to Committee") and bill["Passed"] == "N", number
        assert date(bill["Introduction_date"]) == date(bill["Last_senate_action_date"]), number
        bills.append({"id": number, "title": title, "status": f"Prefiled for the 2027 Regular Session. {committee}.",
                      "action_date": date(bill["Last_senate_action_date"]),
                      "url": BASE + "bill-details/20271/" + number})
    snapshot = {
        "checked_at": args.checked_at,
        "bill_note": "Selected Virginia Senate bills prefiled for the 2027 Regular Session. Committee referrals do not establish hearing dates.",
        "bills": bills, "votes": make_votes(args.input, people),
        "sources": [
            {"label": "Virginia Legislative Information System public CSVs", "url": BASE + "data-files"},
            {"label": "Virginia bill search", "url": BASE + "bill-search"},
            {"label": "Virginia 2027 committee information", "url": BASE + "session-details/20271/committee-information"},
            {"label": "Virginia legislative schedule", "url": BASE + "schedule"},
        ],
    }
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(bills)} watch bills")


if __name__ == "__main__":
    main()
