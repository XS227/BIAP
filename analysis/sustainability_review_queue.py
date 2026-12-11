"""Produce a field-level review queue without filling unknowns with defaults."""
import argparse
import hashlib
import json
from pathlib import Path
from sustainability_intelligence import MIA, ECA, FY, write_json

def blank():
    return {"state":"UNKNOWN","value":None,"sha256":None,"page":None,
            "quote":None,"reviewer":None}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--limit",type=int,default=10)
    args=a.parse_args()
    if not 1<=args.limit<=7600:a.error("invalid limit")
    companies=json.loads((args.out/"universe.json").read_text())["companies"]
    created=0
    for c in companies:
        slug=hashlib.sha256(c["id"].encode()).hexdigest()[:24]
        path=args.out/"screen"/(slug+".json")
        target=args.out/"review"/(slug+".json")
        if not path.exists() or target.exists():continue
        scan=json.loads(path.read_text())
        if not scan.get("hits"):continue
        review={"id":c["id"],"name":c["name"],"fiscal_year":FY,"approved":False,"reviewer":None,
            "mia":{k:blank() for k in sorted(MIA)},
            "pta":{"observations":[],"comparability":blank(),"target":blank(),
                   "baseline":blank(),"direction_definition":blank()},
            "eca":{"assurance_scope":blank(),"assurance_level":blank(),
                   "claims":[{**{k:blank() for k in sorted(ECA)},"claim_id":"GHG-01"}]},
            "source_documents":scan["docs"],"unverified_extraction_leads":scan["hits"]}
        write_json(target,review)
        created+=1
        if created>=args.limit:break
    print(json.dumps({"new_review_templates":created,"approved":0}))
if __name__=="__main__":
    main()
