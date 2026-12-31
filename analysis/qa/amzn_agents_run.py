"""Run the listed-company management agents on the FROZEN AMZN public fixture (no network, no data dir). Usage: python qa/amzn_agents_run.py <fixture.json> <out.json>"""
import hashlib, json, sys
from global_markets.smb import advisor, financial_intel

fx = json.load(open(sys.argv[1]))
profile = {"companyType": "listed", "currency": "USD", "listing": fx["listing"], "name": "Amazon.com Inc"}
adv = advisor.analyze({}, profile, public=fx)
fin = financial_intel.compute({}, profile, fx)
out = {"fixtureSha256": hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest(), "advisor": adv, "financialIntelligence": fin}
json.dump(out, open(sys.argv[2], "w"), sort_keys=True, indent=1, default=str)
print("advisor keys:", sorted(adv.keys()))
print("fin keys:", sorted(fin.keys()))
