"""Reconcile Armstrong's 62 official 2026 precinct PDFs without inferring write-in winners.

Usage: python3 war_map/tools/committee/import-armstrong-2026.py --pdf-dir PATH [--write]
The source index and report URLs are in armstrong-2026-index.json. Run without
--write first to review totals; --write updates the county file and summary.
"""
import argparse,hashlib,json,re,subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--pdf-dir',type=Path,required=True)
parser.add_argument('--write',action='store_true')
args=parser.parse_args()
base=Path(__file__).resolve().parents[2]
file=base/'committee/armstrong.json'
d=json.loads(file.read_text())
links=json.loads((Path(__file__).parent/'armstrong-2026-index.json').read_text())
assert len(d['precincts'])==len(links)==62
new=[]
for i,(p,link) in enumerate(zip(d['precincts'],links),1):
    assert link['url'].endswith(f'/official/{i}.pdf')
    if p['name'] != link['name'] and i not in {16,17,19,20,21,23,24,25,26,42,43}:
        raise ValueError(f'precinct order changed at {i}: {p["name"]} != {link["name"]}')
    pdf=args.pdf_dir/f'{i}.pdf'
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != link['sha256']:
        raise ValueError(f'official PDF {i} has changed; review it and update the source index before importing')
    raw=subprocess.check_output(['pdftotext','-layout',str(pdf),'-'],text=True)
    assert '2026 General Primary Official Results' in raw,(i,p['name'])
    m=re.search(r'COMMITTEEPERSON \(REP\) \(Vote for (\d+)\)(.*?)(?:\f|$)',raw,re.S)
    assert m and int(m.group(1))==2,(i,p['name'])
    s=m.group(2)
    p['source_url']=link['url']
    c=re.search(r'^Candidate\s+Party.*?\n(.*?)^Total Votes',s,re.S|re.M)
    assert c,(i,p['name'])
    ballot=[(n.strip(),int(v.replace(',',''))) for n,v in re.findall(r'^(.+?)\s{2,}REP\s+\d+\s+\d+\s+\d+\s+([\d,]+)\s+',c.group(1),re.M)]
    writeins=[(n.strip(),int(v.replace(',',''))) for n,v in re.findall(r'^(.+?)\s{2,}WRITE-IN\s+\d+\s+\d+\s+\d+\s+([\d,]+)',s,re.M)]
    assert re.search(r'^Unresolved Write-In',s,re.M),(i,p['name'])
    wi=sum(v for _,v in writeins)
    ranked=sorted([(n,v) for n,v in ballot if v>0],key=lambda x:-x[1])
    known=[]
    for j,(name,votes) in enumerate(ranked[:2]):
        next_ballot=ranked[2][1] if len(ranked)>2 else 0
        # A known ballot winner must outrank every possible single write-in
        # and any ballot candidate outside the two available seats.
        if votes>wi and votes>next_ballot:
            known.append(name)
    statuses=[{'seat':f'Committeeperson {j+1}','status':'filled','holder':name} for j,name in enumerate(known)]
    while len(statuses)<2:
        no_other_candidate = wi == 0 and len(ranked) == len(known)
        statuses.append({'seat':f'Committeeperson {len(statuses)+1}', 'status':'empty' if no_other_candidate else 'unknown'})
    p['seats']=statuses
    new.append((i,p['name'],len(known),sum(x['status']=='empty' for x in statuses),wi,ballot))

d['checked_at']=datetime.now(ZoneInfo('America/New_York')).date().isoformat(); d['method']='election_results'; d['as_of']='2026-06-08'
d['sources']=[{'url':'https://www.co.armstrong.pa.us/index.php/county-government-m/elections-voters-registration-m/past-election-results-m-evr?catid=12&id=350%3Aelection-results-official-may-2026-a&layout=edit&view=article','title':'Armstrong County Official Results, General Primary May 2026: links to each of the 62 precinct reports','type':'results','as_of':'2026-06-08'}, {'url':'https://www.co.armstrong.pa.us/images/resources/pastelectionresults/2026/2026may/official/totals.pdf','title':'Armstrong County 2026 Official Total Precinct Results, generated June 8, 2026','type':'results','as_of':'2026-06-08'}]
d['totals']={'precincts':len(d['precincts']),'seats':sum(len(p['seats']) for p in d['precincts']),'filled':sum(s['status']=='filled' for p in d['precincts'] for s in p['seats']),'empty':sum(s['status']=='empty' for p in d['precincts'] for s in p['seats']),'empty_no_filer':0,'unknown':sum(s['status']=='unknown' for p in d['precincts'] for s in p['seats'])}
d['notes']='Statuses come from the county\'s 62 official precinct reports for the May 19, 2026 primary, generated June 8. Each Republican Committeeperson contest elects two. A positive-vote ballot candidate is counted filled only when their tally exceeds every possible individual write-in (bounded by the sum of all write-in votes) and all ballot candidates outside the top two. A seat is empty only when no ballot candidate or write-in vote appears; other seats remain unknown because the official reports do not identify accepted write-in winners. Names on filled seats are on-ballot names exactly as printed. This records election outcomes, not later resignations or appointments.'
print(d['totals'])
print('Precincts with a documented empty seat:',[x[1] for x in new if x[3]])
print('Filled examples:',[x[1:3] for x in new if x[2]][:10])
if args.write:
    file.write_text(json.dumps(d,indent=2)+'\n')
    subprocess.check_call(['node',str(base/'tools/build-committee-summary.mjs')])
