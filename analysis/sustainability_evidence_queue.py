"""Field-specific evidence retrieval, not semantic coding or scoring.
Produces source-linked review candidates for the exact three-agent contracts.
No API key or external transmission; no changes to review approvals.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from sustainability_intelligence import MIA, ECA, normalize, write_json

PATTERNS = {
 "mia.committee_mandate": [r"(?:committee|board).{0,180}(?:mandate|authority|responsibilit|approv|advisory)",r"terms of reference"],
 "mia.board_level_reporting": [r"(?:board|supervisory board).{0,180}(?:report|inform|monitor).{0,120}(?:ESG|sustainab|material)",r"(?:ESG|sustainab).{0,150}(?:reported|presented).{0,100}board"],
 "mia.budget_lines_in_board_reporting": [r"(?:board|committee).{0,220}(?:budget|capex|capital expenditure)",r"(?:budget|capex).{0,160}(?:board|committee)"],
 "mia.formal_budget_allocation_per_topic": [r"(?:financial resources|budget|capex|capital expenditure).{0,150}(?:climate|water|pollution|biodiversity|sustainab)",r"E1[-– ]3.{0,150}(?:resources|actions)"],
 "mia.multi_year_capital_plan": [r"(?:multi.year|long.term|202[5-9]|2030).{0,120}(?:capital expenditure|investment plan|capex)",r"(?:capital expenditure|capex|investment).{0,100}(?:2030|multi.year)"],
 "mia.dma_as_budgeting_input": [r"(?:materiality assessment|material topics|material impacts).{0,250}(?:budget|financial planning|resource allocation)",r"(?:budget|financial planning).{0,250}materiality"],
 "mia.material_topics_total": [r"(?:double materiality|materiality assessment).{0,120}(?:material topics|material matters)",r"material (?:topics|matters|impacts, risks and opportunities)"],
 "mia.material_topics_with_quantified_target": [r"(?:material topics|material matters).{0,200}(?:targets|KPIs)",r"targets and metrics"],
 "mia.targets_linked_to_esrs_datapoints": [r"ESRS.{0,120}(?:targets|metrics)",r"(?:E[1-5]|S[1-4]|G1)[-– ]\d.{0,100}targets"],
 "mia.defined_deadline": [r"(?:target|aim|reduce).{0,100}(?:by 20[2-5]\d|target year)"],
 "mia.defined_baseline": [r"(?:base year|baseline|reference year).{0,100}20[1-2]\d",r"compared (?:to|with).{0,60}20[1-2]\d"],
 "mia.sustainability_in_exec_comp": [r"(?:sustainab|ESG|climate).{0,180}(?:remuneration|compensation|incentive)",r"GOV[-– ]3"],
 "mia.weight_in_variable_pay": [r"(?:ESG|sustainab|climate).{0,140}\d+(?:[.,]\d+)?\s*%.{0,140}(?:variable|incentive|remuneration|bonus)",r"(?:variable|incentive|remuneration|bonus).{0,140}\d+(?:[.,]\d+)?\s*%.{0,140}(?:ESG|sustainab|climate)"],
 "mia.linked_to_material_topics": [r"(?:remuneration|incentive|compensation).{0,180}(?:material topics|materiality|climate|ESG)",r"GOV[-– ]3"],
 "mia.accountable_owner": [r"(?:responsible|accountable) for.{0,100}(?:sustainab|climate|ESG|emission)",r"(?:sustainab|climate|ESG).{0,120}(?:responsibility|ownership)"],
 "mia.escalation_route": [r"(?:escalat|reporting line|reports to).{0,130}(?:board|committee|management)",r"(?:board|committee|management).{0,130}escalat"],
 "mia.recurring_monitoring": [r"(?:quarterly|monthly|annually|regularly).{0,100}(?:monitor|review|report|assess)",r"(?:monitor|review|report).{0,100}(?:quarterly|monthly|annually|regularly)"],
 "mia.feedback_into_decisions": [r"(?:monitor|review|performance).{0,150}(?:decision.making|adjust|revis|resource allocation)",r"(?:decision.making|adjust|revis).{0,150}(?:monitor|performance)"],
 "mia.deviation_triggered_corrective_action": [r"(?:deviation|shortfall|missed target|off.track|non.compliance).{0,180}(?:corrective|remedial|adjust|action)",r"corrective action"],
 "mia.corrective_action_followup": [r"(?:corrective|remedial).{0,150}(?:follow.up|monitor|effectiveness|closure|verification)",r"(?:follow.up|monitor|effectiveness).{0,150}corrective"],
 "pta.observations": [r"(?:scope\s*1|scope\s*2|GHG emissions).{0,180}(?:2024|2023|2022|tCO2|CO₂)",r"(?:2024.{0,80}2023|2023.{0,80}2024).{0,200}(?:emissions|scope)"],
 "pta.comparability": [r"(?:restat|recalculat|methodolog|boundary|comparab).{0,160}(?:emissions|scope|2023|2022|baseline)",r"(?:emissions|scope).{0,180}(?:restat|methodolog|boundary|comparab)"],
 "pta.target": [r"(?:reduce|reduction).{0,120}(?:emissions|scope).{0,120}(?:2030|2050|202[5-9])",r"emission.{0,100}target"],
 "pta.baseline": [r"(?:base year|baseline|reference year).{0,120}20[1-2]\d"],
 "pta.direction_definition": [r"(?:reduce|reduction).{0,100}(?:emissions|GHG|scope)"],
 "eca.assurance_scope": [r"(?:assurance engagement|assurance report).{0,170}(?:sustainability statement|selected|indicators|non.financial)",r"(?:sustainability statement|selected indicators).{0,150}assurance"],
 "eca.assurance_level": [r"(?:limited|reasonable) assurance.{0,180}(?:engagement|conclusion|opinion|sustainability)",r"ISAE\s*3000"],
 "eca.metric": [r"(?:emissions|scope\s*1|scope\s*2).{0,120}(?:CO₂|CO2|tonnes|metric|KPI)"],
 "eca.baseline": [r"(?:base year|baseline|reference year).{0,120}20[1-2]\d"],
 "eca.target": [r"(?:emissions|climate).{0,130}(?:target|2030|2050)"],
 "eca.actual": [r"(?:emissions|scope\s*1|scope\s*2).{0,160}(?:2024|2023)"],
 "eca.owner": [r"(?:responsible|accountable|owner).{0,100}(?:climate|emissions|sustainab)"],
 "eca.action": [r"(?:decarboni[sz]ation|emissions reduction|climate).{0,100}(?:action|measure|initiative|investment)"],
 "eca.feedback": [r"(?:climate|emission|target).{0,120}(?:monitor|review|progress)"],
 "eca.corrective_action": [r"(?:deviation|off.track|shortfall|missed target).{0,150}(?:action|correct|remedi|adjust)"],
 "eca.assured": [r"(?:assurance|assured).{0,160}(?:GHG|scope\s*1|scope\s*2|emissions)",r"(?:GHG|scope\s*1|scope\s*2|emissions).{0,160}assurance"],
}
assert set("mia."+k for k in MIA).issubset(PATTERNS)
assert set("eca."+k for k in ECA).issubset(PATTERNS)

def retrieve(scan, out, top=3):
    all_fields={k:[] for k in PATTERNS}
    docs=out/"documents"
    for d in scan.get("docs",[]):
        sha=d["sha256"]
        if not re.fullmatch(r"[a-f0-9]{64}",sha):continue
        try:
            if hashlib.sha256((docs/(sha+".bin")).read_bytes()).hexdigest()!=sha:continue
            pages=json.loads((docs/(sha+".json")).read_text())["pages"]
        except (OSError,ValueError,KeyError):continue
        for n,text in enumerate(pages,1):
            t=normalize(text)
            for field,patterns in PATTERNS.items():
                for rank,pattern in enumerate(patterns):
                    m=re.search(pattern,t,re.I)
                    if not m:continue
                    quote=t[max(0,m.start()-160):min(len(t),m.end()+220)]
                    all_fields[field].append({"sha256":sha,"page":n,"quote":quote,
                        "url":d["url"],"rank":rank,"state":"UNREVIEWED_LEAD"})
                    break
    for field,items in all_fields.items():
        items.sort(key=lambda i:(i["rank"],i["page"],i["sha256"]))
        chosen=[];seen=set()
        for item in items:
            key=(item["sha256"],item["page"])
            if key not in seen:
                chosen.append(item);seen.add(key)
            if len(chosen)>=top:break
        all_fields[field]=chosen
    return all_fields

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--top",type=int,default=3)
    args=a.parse_args()
    if not 1<=args.top<=10:a.error("invalid top")
    stats=Counter()
    for path in sorted((args.out/"screen").glob("*.json")):
        scan=json.loads(path.read_text())
        fields=retrieve(scan,args.out,args.top)
        write_json(args.out/"field-leads"/path.name,{"id":scan["id"],"fields":fields,
          "status":"UNREVIEWED_LEADS_ONLY","approved":False})
        stats["screened"]+=1
        stats["field_leads"]+=sum(len(v) for v in fields.values())
        stats["with_any"]+=bool(any(fields.values()))
        stats["with_all_agent_leads"]+=all(any(v for k,v in fields.items() if k.startswith(p))
            for p in ("mia.","pta.","eca."))
    write_json(args.out/"field_leads_summary.json",dict(stats))
    print(json.dumps(dict(stats)))
if __name__=="__main__":
    main()
