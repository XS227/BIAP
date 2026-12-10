"""Apply source-anchored supplemental FY2024 coding to the research archive.
Never changes an approval or runs any agent. Source hashes and unique anchors
must match the archived document. Dry run by default.
"""
import argparse
import hashlib
import json
from pathlib import Path
from sustainability_intelligence import normalize, evidence_ok, gate, write_json

PATCHES = {
    "ISIN:DE0005557508": {
        "sha": "18805e981c9e15224897d8ef162d29dd7ffe20c0b6075263777654fedbfd3a71",
        "url": "https://report.telekom.com/annual-report-2024/sustainability-statement/general-information/esrs-2-general-disclosures.html",
        "fields": [
            ("committee_mandate", "preparatory body", "advisory",
             "Global CR Board prepares decisions for the Board of Management; independent resource-allocation authority not established."),
            ("accountable_owner", "responsible for GCR", True,
             "Chair of management board owns Group Corporate Responsibility; not necessarily sole owner of each climate action."),
            ("deviation_triggered_corrective_action", "Deviations from the Group strategy", True,
             "Group-level deviation reporting and corresponding mitigation actions; not evidence of a particular climate target correction."),
            ("material_topics_total", "Transition to the ESRS", 6,
             "Count distinct topical standards in transition table: E1, E5, S1, S2, S4, G1. Topical standard level."),
            ("defined_deadline", "55 % against the 2020", True,
             "Climate goal has an explicit 2030 deadline; not universal coverage."),
            ("defined_baseline", "55 % against the 2020", True,
             "Climate goal specifies base year 2020."),
        ],
        "supplement": {
            "topic_map": {"E1":"dated 55% reduction by 2030 vs 2020",
                          "E5":"near-complete circularity by 2030; exact quantitative criterion pending",
                          "S1":"30% female management representation by 2025",
                          "S2":"target disclosure review pending",
                          "S4":"over 80 million digital-society beneficiaries during 2024–2027",
                          "G1":"target disclosure review pending"},
            "target_count_status":"LOWER_BOUND_3_OF_6_NOT_EXACT",
            "incentive_components":{"STI_ESG_fraction":1/3,"LTI_social_fraction":0.5,
                                    "combined_variable_weight":None,
                                    "note":"Different denominators and T-Mobile US exclusion; no aggregate inferred.",
                                    "source":"ESRS 2 GOV-3 and FY2024 remuneration report",
                                    "url":"https://report.telekom.com/remuneration-2024/remuneration-report/remuneration-of-the-board-of-management/overview-of-the-remuneration-system-in-2024/performance-based-remuneration-components.html"},
            "budget_link":{"status":"PARTIAL_NOT_CODED",
                           "note":"Environmental incentive targets are derived from annual planning budget values; no explicit DMA-to-budget linkage for all topics established."},
            "source_review_note":"Official FY2024 general disclosures, transition table, GOV-1/2/3 and sustainability goals. Each field still requires independent semantic review."
        }
    }
}

def apply(out, key, spec, write):
    slug=hashlib.sha256(key.encode()).hexdigest()[:24]
    dest=out/"coded-preliminary"/(slug+".json")
    r=json.loads(dest.read_text())
    if r.get("approved") or r.get("id") != key:
        raise ValueError("approved record or identity mismatch")
    scan=json.loads((out/"screen"/(slug+".json")).read_text())
    sha=spec["sha"]
    docs={d["sha256"] for d in scan["docs"]}
    if sha not in docs or not any(d["sha256"]==sha and d["url"]==spec["url"] for d in scan["docs"]):
        raise ValueError("source not registered for issuer")
    folder=out/"documents"
    if hashlib.sha256((folder/(sha+".bin")).read_bytes()).hexdigest()!=sha:
        raise ValueError("source hash mismatch")
    pages=json.loads((folder/(sha+".json")).read_text())["pages"]
    updates=[];skipped=[]
    old=json.loads(dest.read_text())
    for field,anchor,value,note in spec["fields"]:
        if r["mia"].get(field,{}).get("state") in ("PRESENT","ABSENT"):
            skipped.append([field,"already coded"]);continue
        occurrences=[]
        for n,t0 in enumerate(pages,1):
            t=normalize(t0)
            start=0
            while True:
                i=t.find(anchor,start)
                if i<0:break
                occurrences.append((n,t,i));start=i+len(anchor)
        # Repeated headings/anchors require independent selection rather than guessing.
        if len(occurrences)!=1:
            skipped.append([field,f"anchor count {len(occurrences)}"]);continue
        n,t,i=occurrences[0]
        quote=t[max(0,i-120):min(len(t),i+len(anchor)+300)]
        item={"state":"PRESENT","value":value,"sha256":sha,"page":n,"quote":quote,
              "reviewer":"assistant preliminary coding; independent review pending","note":note}
        if not evidence_ok(item,docs,out):
            skipped.append([field,"source check failed"]);continue
        r["mia"][field]=item;updates.append(field)
    r["supplement_2026_12_10"]=spec["supplement"]
    if write:
        history=out/"coding-history"/(slug+"-before-source-supplement.json")
        if not history.exists():write_json(history,old)
        write_json(dest,r)
    return {"id":key,"updated":updates,"skipped":skipped,"written":write,
            "remaining":gate(r,scan,out),"approved":False}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--apply",action="store_true")
    args=a.parse_args()
    results=[]
    for key,spec in PATCHES.items():
        try:results.append(apply(args.out,key,spec,args.apply))
        except (OSError,ValueError,TypeError,KeyError) as e:
            results.append({"id":key,"error":str(e),"approved":False})
    if args.apply:write_json(args.out/"source_supplement_2026-12-10.json",results)
    print(json.dumps(results,indent=2,ensure_ascii=False))
if __name__=="__main__":
    main()
