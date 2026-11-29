#!/usr/bin/env python3
"""Build Tennessee atlas records from downloaded official GA 114 bill pages."""
import argparse
from collections import defaultdict
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import unicodedata

BILLS = {
    "HB0029": (923, "Chiropractic reimbursement parity", "Requires certain insurers to reimburse chiropractic physicians at physician rates for the same services."),
    "HB0940": (584, "Personal watercraft operator age", "Raises the usual minimum age for unsupervised operation from 12 to 14, with a limited weekday exception."),
    "HB0957": (621, "Paid foster placement leave for state employees", "Grants eligible state employees mandatory paid leave for fostering a minor child."),
    "HB1194": (622, "Tennessee Lawful Employment Act private employer definition", "Defines private employer for purposes of the Lawful Employment Act."),
    "HB1263": (936, "Voluntary surrender of parental rights", "The later effective date applies to portions of the new voluntary surrender procedure."),
    "HB1504": (944, "State Capitol protection zone", "Creates a protection zone around specified state Capitol buildings and related grounds and streets."),
    "HB1913": (994, "Regulatory Freedom Act of 2026", "Enacts the Regulatory Freedom Act of 2026."),
    "HB1956": (995, "Cancer drug step therapy coverage", "Extends restrictions on step therapy for covered prescription drugs to all diagnosed cancers."),
    "HB1979": (997, "Promising Futures Act", "The enactment report lists January 1 as one of two effective dates for the act."),
}
REPORT = "https://capitol.tn.gov/Archives/Joint/publications/PublicChapters/2026/PublicChapters_202607.pdf"
BILL_URL = "https://wapp.capitol.tn.gov/apps/BillInfo/Default?BillNumber={bill}&GA=114"
LABELS = {"ayes": "Yea", "noes": "Nay", "present and not voting": "Present"}
MEMBER_LABELS = {"voting aye": "Yea", "voting no": "Nay", "present and not voting": "Present"}
HEADER = re.compile(r"^(HB\d+|SB\d+) by .+? - FLOOR VOTE:\s*(.*?)\s+(\d+/\d+/\d{4})$", re.I)
ROLL_COUNT = re.compile(r"^(Ayes|Noes|Present and not voting)\.*\s*(\d+)$", re.I)
MEMBER_ROLL = re.compile(r"^(Representatives|Senators) (voting Aye|voting No|present and not voting) (?:were|was):\s*(.*?)\s*--\s*(\d+)\.?$", re.I)


def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]+>", "", s)).split())


def norm(s):
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()))


def iso(s):
    return datetime.strptime(s, "%m/%d/%Y").date().isoformat()


def aliases(people):
    keyed = defaultdict(set)
    for person in people:
        words = norm(person["name"]).split()
        parts = words[1:] if words[-1] not in {"jr", "sr", "ii", "iii"} else words[1:-1]
        if not parts:
            continue
        for family in {" ".join(parts), parts[-1]}:
            keyed[(person["chamber"], family)].add(person["id"])
            keyed[(person["chamber"], f"{family} {words[0][0]}")].add(person["id"])
    return keyed


def parse_roster_label(label):
    return norm(re.sub(r"^Mr\. Speaker\s+", "", label, flags=re.I))


def votes_in(page, bill, people, bill_title):
    section = re.search(r'id="tabpanel-votes".*?</li>', page, re.S).group()
    for panel, table in re.findall(r'<asp:panel\b[^>]*?aria-label="(.*?)".*?<p>(.*?)</p>', section, re.S | re.I):
        chamber = "lower" if panel.startswith("House") else "upper"
        rows = [clean(line) for line in re.split(r"<br\s*/?>", table)]
        for i, row in enumerate(rows):
            heading = HEADER.fullmatch(row)
            if not heading:
                continue
            counts, labels = {}, {}
            for sub in rows[i+1:]:
                if not sub or sub == "Passed" or sub == "Failed":
                    continue
                if match := ROLL_COUNT.fullmatch(sub):
                    counts[LABELS[match[1].lower()]] = int(match[2])
                elif match := MEMBER_ROLL.fullmatch(sub):
                    group = MEMBER_LABELS[match[2].lower()]
                    names = [x.strip() for x in match[3].split(",")]
                    assert len(names) == int(match[4]), (bill, heading[0], match[0])
                    labels[group] = names
                else:
                    break
            if not counts or not labels:
                continue
            assert all(len(labels.get(k, [])) == v for k, v in counts.items()), (bill, heading[0], counts, labels)
            assert all(k in counts for k in labels)
            chosen, missed = {}, []
            for label, names in labels.items():
                for name in names:
                    hits = people[(chamber, parse_roster_label(name))]
                    if len(hits) == 1:
                        person = next(iter(hits))
                        assert person not in chosen, (bill, heading[0], name)
                        chosen[person] = label
                    else:
                        missed.append(name)
            if not chosen:
                continue
            motion = heading[2].title().replace("Message Calendar ", "").replace("Regular Calendar ", "")
            yield {
                "id": f"{bill}-{chamber}-{i}",
                "title": f"{bill} {bill_title} — {motion}",
                "date": iso(heading[3]),
                "chamber": chamber,
                "url": BILL_URL.format(bill=bill) + "#votes",
                "bill_url": BILL_URL.format(bill=bill),
                "choices": chosen,
                "official_counts": counts,
                "unmatched_member_labels": missed,
            }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cache", required=True, type=Path)
    p.add_argument("--roster", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--checked-at", required=True)
    args = p.parse_args()
    keys = aliases(json.loads(args.roster.read_text())["people"])
    bank = []
    measures = []
    for bill, (chapter, title, status) in BILLS.items():
        page = (args.cache / f"{bill}.html").read_text()
        official = re.search(r"Effective date\(s\)[^<]*01/01/2027</td>\s*<td[^>]*>(\d+/\d+/\d{4})", page)
        assert official, bill
        assert re.search(rf"Pub\. Ch\. {chapter}\b", page, re.I), bill
        measures.append({
            "id":bill, "title":title,
            "status":f"Enacted as Public Chapter {chapter}, with a January 1, 2027 effective date. {status}",
            "action_date":iso(official[1]), "url":BILL_URL.format(bill=bill), "source_url":REPORT,
        })
        subset = list(votes_in(page, bill, keys, title))
        for vote in subset:
            print(vote["id"], len(vote["choices"]), vote["official_counts"], vote["unmatched_member_labels"])
        bank.extend(subset)
    result = {
        "checked_at": args.checked_at,
        "bill_note": "These watch bills were enacted in 2026 and have provisions taking effect January 1, 2027. The listed action dates are when the effective-date action was recorded in the bill history.",
        "sources": [
            {"label":"Tennessee General Assembly effective dates report","url":REPORT},
            {"label":"House Journals, 114th General Assembly","url":"https://wapp.capitol.tn.gov/apps/Publications/Journal?chamber=H&ga=114"},
            {"label":"Senate Journals, 114th General Assembly","url":"https://wapp.capitol.tn.gov/apps/Publications/Journal?chamber=S&ga=114"},
        ],
        "bills":measures, "votes":sorted(bank,key=lambda x:x["date"],reverse=True),
    }
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")

if __name__ == "__main__":
    main()
