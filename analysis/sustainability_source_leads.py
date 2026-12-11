"""Resolve website leads by exact public ISIN, not company-name guesses.
Never auto-promote a third-party lead to a verified issuer source.
Run after sustainability_intelligence has frozen universe.json.
"""
import argparse
import json
import re
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from sustainability_intelligence import write_json, stamp

ENDPOINT="https://query.wikidata.org/sparql"

def lookup(isins, contact):
    values=" ".join('"'+s+'"' for s in isins)
    query=("SELECT DISTINCT ?isin ?entity ?site WHERE { VALUES ?isin { "+values+
           " } ?entity wdt:P946 ?isin ; wdt:P856 ?site . }")
    req=Request(ENDPOINT, data=urlencode({"query":query,"format":"json"}).encode(),
        headers={"User-Agent":"BIAP-SustainabilityResearch/0.1 ("+contact+")",
                 "Accept":"application/sparql-results+json",
                 "Content-Type":"application/x-www-form-urlencoded"})
    with urlopen(req, timeout=40) as r:
        raw=r.read(8*1024*1024+1)
        if len(raw)>8*1024*1024:raise ValueError("response too large")
        return json.loads(raw)["results"]["bindings"]

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--contact",required=True,help="Research operator contact for public API user-agent")
    a.add_argument("--limit",type=int,default=200)
    a.add_argument("--retry-unresolved",action="store_true")
    args=a.parse_args()
    if not 1<=args.limit<=7600:a.error("invalid limit")
    if not args.contact.strip() or "\n" in args.contact or "\r" in args.contact:a.error("invalid contact")
    companies=json.loads((args.out/"universe.json").read_text())["companies"]
    path=args.out/"website_leads.json"
    leads=json.loads(path.read_text()) if path.exists() else {}
    pending={}
    for c in companies:
        key=c["id"];isin=c.get("isin","")
        if key in leads and not (args.retry_unresolved and leads[key]["status"]!="LEADS_ONLY"):
            continue
        if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",isin):
            pending.setdefault(isin,[]).append(c)
        else:
            leads[key]={"status":"NO_ISIN","urls":c.get("site_leads",[]),"verified":False}
    batch=list(pending)[:args.limit]
    for i in range(0,len(batch),20):
        isins=batch[i:i+20]
        try:
            rows=lookup(isins,args.contact)
        except Exception as e:
            print("Public lookup stopped; partial state saved:",str(e))
            break
        for isin in isins:
            matches=[r for r in rows if r.get("isin",{}).get("value")==isin]
            for c in pending[isin]:
                urls=set(c.get("site_leads",[]))
                entities=set()
                for r in matches:
                    u=r.get("site",{}).get("value","")
                    if urlsplit(u).scheme=="https" and urlsplit(u).hostname:
                        urls.add(u);entities.add(r.get("entity",{}).get("value",""))
                leads[c["id"]]={"name":c["name"],"isin":isin,"urls":sorted(urls),
                    "entity_leads":sorted(entities),"status":"LEADS_ONLY" if urls else "NO_MATCH",
                    "verified":False,"source":ENDPOINT,"checked_at":stamp()}
        write_json(path,leads)
        time.sleep(3)
    write_json(path,leads)
    print(json.dumps({"issuer_lead_records":len(leads),"verified":0,
        "with_url_leads":sum(bool(v.get("urls")) for v in leads.values())},indent=2))
if __name__=="__main__":
    main()
