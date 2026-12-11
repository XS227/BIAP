"""Read-only BIAP universe screening for FY2024 sustainability research.
Discovery hits are leads, never agent-ready inputs. No production writes.
Run from analysis/: python -m sustainability_intelligence --help
"""
import argparse
import csv
import hashlib
import io
import ipaddress
import json
import math
import re
import socket
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.robotparser import RobotFileParser

FY = 2024
UA = "BIAP-SustainabilityResearch/0.1"
MAX_BYTES = 30 * 1024 * 1024
TOPICS = {
    "MIA-R": {
        "governance": r"board oversight|supervisory board|sustainability committee",
        "budget": r"capital expenditure|investment plan|financial resources|operating expenditure",
        "kpi": r"material topics|material impacts|quantified target",
        "incentive": r"variable remuneration|variable compensation|incentive plan",
        "accountability": r"responsible for|accountable for|escalation",
        "feedback_corrective": r"corrective action|deviation|remedial action|monitoring progress",
    },
    "PTA-R": {"history": r"scope\s*1|scope\s*2|greenhouse gas emissions",
              "target": r"base year|baseline|2030|emission reduction target"},
    "ECA": {"claim": r"progress against|actual performance|target achievement",
            "assurance": r"limited assurance|reasonable assurance|independent assurance",
            "action": r"action plan|corrective action|remediation"},
}
MIA = set("""committee_mandate board_level_reporting budget_lines_in_board_reporting
formal_budget_allocation_per_topic multi_year_capital_plan dma_as_budgeting_input
material_topics_total material_topics_with_quantified_target targets_linked_to_esrs_datapoints
defined_deadline defined_baseline sustainability_in_exec_comp weight_in_variable_pay
linked_to_material_topics accountable_owner escalation_route recurring_monitoring
feedback_into_decisions deviation_triggered_corrective_action corrective_action_followup""".split())
ECA = set("metric baseline target actual owner action feedback corrective_action assured".split())

def stamp():
    return datetime.now(timezone.utc).isoformat()

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)

def universe(root):
    """Actual BIAP PersistentUniverseProvider schema v24. No provider refresh."""
    groups = {}
    errors = []
    for path in sorted((root / "universe").glob("*/*.json")):
        try:
            p = json.loads(path.read_text(encoding="utf-8"))
            if p.get("schemaVersion") != 24 or not isinstance(p.get("instruments"), list):
                raise ValueError("unsupported snapshot schema")
            for r in p["instruments"]:
                if not all(r.get(k) for k in ("name", "ticker", "country", "exchange")):
                    continue
                lei = str(r.get("lei") or "").upper()
                isin = str(r.get("isin") or "").upper()
                key = "LEI:"+lei if len(lei)==20 else ("ISIN:"+isin if len(isin)==12 else
                       ":".join(str(r[k]).upper() for k in ("country","exchange","ticker")))
                g = groups.setdefault(key, {"id":key,"name":r["name"],"country":r["country"],
                    "sector":r.get("sector"),"lei":lei,"isin":isin,"listings":[],
                    "site_leads":[]})
                g["listings"].append({"ticker":r["ticker"],"exchange":r["exchange"],
                    "snapshot":str(path),"fetched_at":p.get("fetchedAt")})
                raw = r.get("raw_provider_fields") or {}
                for k in ("website","official_website","issuer_website","company_website"):
                    if isinstance(raw.get(k),str) and raw[k] not in g["site_leads"]:
                        g["site_leads"].append(raw[k])
        except (ValueError, OSError, TypeError, AttributeError) as e:
            errors.append({"file":str(path),"error":str(e)})
    return list(groups.values()), errors

def safe_url(url):
    p = urlsplit(url)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.port not in (None,443):
        raise ValueError("HTTPS public source required")
    for a in socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(a[4][0]).is_global:
            raise ValueError("nonpublic destination")
    return url

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Fetcher:
    def __init__(self):
        self.opener=build_opener(NoRedirect())
        self.robots={}
        self.last={}
    def raw(self,url,limit=MAX_BYTES):
        safe_url(url)
        host=urlsplit(url).hostname
        time.sleep(max(0, 1.5-(time.monotonic()-self.last.get(host,0))))
        self.last[host]=time.monotonic()
        with self.opener.open(Request(url,headers={"User-Agent":UA}),timeout=20) as r:
            body=r.read(limit+1)
            if len(body)>limit: raise ValueError("download size limit")
            return body,r.headers.get_content_type()
    def get(self,url):
        p=urlsplit(safe_url(url)); origin=p.scheme+"://"+p.netloc
        if origin not in self.robots:
            rp=RobotFileParser()
            try:
                raw,_=self.raw(origin+"/robots.txt",512*1024)
                rp.parse(raw.decode("utf-8","replace").splitlines())
            except Exception:
                # Fail closed, including unavailable robots and redirects.
                rp.parse(["User-agent: *","Disallow: /"])
            self.robots[origin]=rp
        if not self.robots[origin].can_fetch(UA,url):
            raise ValueError("robots unavailable or disallowed")
        return self.raw(url)

class Page(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.words=[];self.href=None;self.label=[]
        self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.skip+=1
        if tag=="a":self.href=dict(attrs).get("href");self.label=[]
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.skip=max(0,self.skip-1)
        if tag=="a" and self.href:
            self.links.append((self.href," ".join(self.label)));self.href=None
    def handle_data(self,data):
        if not self.skip:
            self.words.append(data)
            if self.href:self.label.append(data)

def pages(body,ctype):
    if body.startswith(b"%PDF"):
        from pypdf import PdfReader
        pdf=PdfReader(io.BytesIO(body))
        if len(pdf.pages)>1000:raise ValueError("PDF page limit")
        return [p.extract_text() or "" for p in pdf.pages], []
    if ctype not in ("text/html","application/xhtml+xml","text/plain"):
        raise ValueError("unsupported report format")
    page=Page();page.feed(body.decode("utf-8","replace"))
    return [" ".join(page.words)],page.links

def normalize(s):
    return " ".join(s.split())

def discover(company,seed,out,fetch,max_pages):
    """Seed domains must be verified by issuer identity, not keyword matching."""
    roots=seed.get("urls",[])
    allowed={urlsplit(x).hostname for x in roots}
    todo=deque(roots);seen=set();docs=[];errors=[];hits=[]
    while todo and len(seen)<max_pages:
        u=todo.popleft().split("#")[0]
        if u in seen or urlsplit(u).hostname not in allowed:continue
        seen.add(u)
        try:
            body,ctype=fetch.get(u)
            sha=hashlib.sha256(body).hexdigest()
            texts,links=pages(body,ctype)
            report=bool(re.search(r"2024",u+" "+normalize(" ".join(texts))[:12000]))
            if report:
                folder=out/"documents";folder.mkdir(parents=True,exist_ok=True)
                binary=folder/(sha+".bin")
                if not binary.exists():binary.write_bytes(body)
                write_json(folder/(sha+".json"),{"pages":texts})
                docs.append({"url":u,"sha256":sha,"pages":len(texts),"retrieved_at":stamp()})
                for n,t in enumerate(texts,1):
                    t=normalize(t)
                    for agent,fields in TOPICS.items():
                        for field,pattern in fields.items():
                            m=re.search(pattern,t,re.I)
                            if m:
                                hits.append({"agent":agent,"field":field,"sha256":sha,"page":n,
                                    "quote":t[max(0,m.start()-120):m.end()+180]})
            for href,label in links:
                dest=urljoin(u,href).split("#")[0]
                if urlsplit(dest).hostname in allowed and re.search(
                    r"sustainab|annual.report|integrated.report|esrs|remunerat|assurance|esg|investor|reporting",
                    href+" "+label,re.I):
                    if not re.search(r"20(?:1[0-9]|2[0-3]|2[5-9])",href+" "+label) or "2024" in href+" "+label:
                        if dest not in seen and len(todo)<max_pages*4:todo.append(dest)
        except Exception as e:
            errors.append({"url":u,"error":str(e)})
    return {"id":company["id"],"status":"LEADS_ONLY" if hits else "NO_EVIDENCE_LEADS",
            "docs":docs,"hits":hits,"errors":errors,"checked_at":stamp()}

def evidence_ok(item,docs,out):
    if not isinstance(item,dict) or item.get("state") not in ("PRESENT","ABSENT"):
        return False
    sha=item.get("sha256")
    if sha not in docs or not re.fullmatch(r"[a-f0-9]{64}",sha or ""):return False
    try:
        folder=out/"documents"
        if hashlib.sha256((folder/(sha+".bin")).read_bytes()).hexdigest()!=sha:return False
        page=item["page"]; q=normalize(item["quote"])
        ps=json.loads((folder/(sha+".json")).read_text())["pages"]
        return (type(page) is int and 1<=page<=len(ps) and len(q)>=12 and
                q in normalize(ps[page-1]) and item.get("reviewer") and
                item.get("value") is not None)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False

def finite(v):
    return type(v) in (float,int) and math.isfinite(v)

def gate(review,scan,out):
    """Only reviewed, page-linked evidence can pass. Does not run any agent."""
    if not review or review.get("fiscal_year")!=FY or review.get("id")!=scan.get("id"):
        return ["review_missing_or_identity_mismatch"]
    docs={d["sha256"] for d in scan.get("docs",[])}
    ok=lambda x:evidence_ok(x,docs,out)
    missing=[]
    mia=review.get("mia",{})
    for k in sorted(MIA):
        if not ok(mia.get(k)):missing.append("MIA:"+k)
    p=review.get("pta",{})
    obs=p.get("observations",[])
    years=[o.get("year") for o in obs if isinstance(o,dict)]
    bases={(o.get("metric"),o.get("unit"),o.get("boundary"),o.get("method")) for o in obs
           if isinstance(o,dict)}
    if (len(obs)<3 or len(years)!=len(obs) or any(type(y) is not int or y>FY for y in years)
        or len(set(years))!=len(years) or FY not in years or len(bases)!=1
        or not all(all(b) for b in bases)
        or not all(ok(o) and finite(o.get("value")) for o in obs)
        or not ok(p.get("comparability")) or p["comparability"].get("value") is not True):
        missing.append("PTA:comparable_history")
    for k in ("target","baseline","direction_definition"):
        if not ok(p.get(k)):missing.append("PTA:"+k)
    eca=review.get("eca",{})
    for k in ("assurance_scope","assurance_level"):
        if not ok(eca.get(k)):missing.append("ECA:"+k)
    claims=eca.get("claims",[])
    if not claims:missing.append("ECA:claims")
    for i,claim in enumerate(claims):
        for k in sorted(ECA):
            if not ok(claim.get(k)):missing.append("ECA:"+str(i)+":"+k)
    # Human signoff is a separate control, never inferred from text hits.
    if review.get("approved") is not True or not review.get("reviewer"):
        missing.append("review_signoff")
    return missing

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--data-root",type=Path,default=Path("/var/lib/biap-global"))
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--seeds",type=Path,help="JSON keyed by issuer id, with verified=true, urls and identity_reference")
    a.add_argument("--limit",type=int,default=10)
    a.add_argument("--max-pages",type=int,default=12)
    a.add_argument("--scan",action="store_true",help="Opt in to public document network requests")
    a.add_argument("--retry",action="store_true")
    args=a.parse_args()
    if args.out.resolve().is_relative_to(args.data_root.resolve()):
        a.error("research output must be separate from production data")
    if not 1<=args.limit<=7600 or not 1<=args.max_pages<=50:a.error("invalid limits")
    args.out.mkdir(parents=True,exist_ok=True)
    # Freeze the input universe, rather than silently mixing snapshot dates.
    frozen=args.out/"universe.json"
    if frozen.exists():
        payload=json.loads(frozen.read_text());companies=payload["companies"];errors=payload["errors"]
    else:
        companies,errors=universe(args.data_root)
        if not companies:raise SystemExit("No usable universe snapshots. Nothing screened.")
        write_json(frozen,{"frozen_at":stamp(),"companies":companies,"errors":errors})
    seeds=json.loads(args.seeds.read_text()) if args.seeds else {}
    fetch=Fetcher();scanned=0;rows=[]
    for c in companies:
        key=c["id"];slug=hashlib.sha256(key.encode()).hexdigest()[:24]
        path=args.out/"screen"/(slug+".json")
        seed=seeds.get(key,{})
        verified=seed.get("verified") is True and seed.get("identity_reference") and seed.get("urls")
        if args.scan and verified and scanned<args.limit and (args.retry or not path.exists()):
            write_json(path,discover(c,seed,args.out,fetch,args.max_pages));scanned+=1
        result=json.loads(path.read_text()) if path.exists() else {"id":key,"status":"PENDING" if verified else "NEEDS_VERIFIED_SOURCE","docs":[]}
        reviewpath=args.out/"review"/(slug+".json")
        review=json.loads(reviewpath.read_text()) if reviewpath.exists() else None
        try:missing=gate(review,result,args.out)
        except (TypeError,KeyError,ValueError,AttributeError):missing=["invalid_review_schema"]
        rows.append({"id":key,"name":c["name"],"country":c["country"],"sector":c["sector"],
            "screen_status":result["status"],"documents":len(result["docs"]),
            "review_file":str(reviewpath),"ready":not missing,"missing":";".join(missing)})
    with (args.out/"screening.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps({"frozen_issuer_candidates":len(rows),"screened_this_run":scanned,
        "ready":sum(r["ready"] for r in rows),"snapshot_errors":len(errors),
        "needs_verified_source":sum(r["screen_status"]=="NEEDS_VERIFIED_SOURCE" for r in rows)},indent=2))
if __name__=="__main__":
    main()
