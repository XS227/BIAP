#!/usr/bin/env python3
"""Live end-to-end check of the My Company API against a running test server, with the Fjordbakeri AS fixtures and expected values computed here.
usage: STAGING_URL=https://host/smb-test STAGING_TOKEN_FILE=<file> live_e2e.py     (use a throw-away user token: it deletes what it saved). Prints PASS/FAIL lines only."""
import base64, io, json, os, sys, urllib.error, urllib.request
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
BASE = os.environ["STAGING_URL"].rstrip("/") + "/global/smb"
TOKEN = Path(os.environ["STAGING_TOKEN_FILE"]).read_text().strip()
results = []

def call(method, path, body=None, token=TOKEN):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    try:
        r = urllib.request.urlopen(req, timeout=90); return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b"{}")
        except Exception: return e.code, {}
def check(name, ok, detail=""):
    ok = bool(ok); results.append(ok); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
def close(a, b, eps=0.001): return a is not None and abs(a - b) < eps
def csvrows(rel):
    lines = (REPO / rel).read_text().strip().splitlines(); h = lines[0].split(","); return [dict(zip(h, l.split(","))) for l in lines[1:]]
def b64(p): return base64.b64encode(Path(p).read_bytes()).decode()

MODS = ["risk", "kpi", "campaign", "pricing", "unit_economics", "journey", "behavior", "voc", "governance"]
SRC = {m: ("docs/smb/samples" if m in ("risk", "kpi") else "docs/smb/templates") + f"/{m}.csv" for m in MODS}

check("no token -> 401", call("GET", "/spec", token=None)[0] == 401)
check("garbage token -> 401", call("GET", "/spec", token="x" * 40)[0] == 401)
st, spec = call("GET", "/spec"); check("spec lists nine modules", st == 200 and len(spec["modules"]) == 9)
for m in MODS: call("DELETE", f"/datasets/{m}")

# manual entry (rows typed as strings) for risk: two years
risk_rows = csvrows(SRC["risk"])
st, r = call("PUT", "/datasets/risk", {"rows": risk_rows, "source": "manual"}); check("manual risk saved", st == 200 and r.get("saved"), r)
st, c = call("POST", "/compute/risk"); years = {y["period"]: y for y in c.get("years", [])}
n = lambda row, k: float(row[k]); r25 = next(x for x in risk_rows if x["period"] == "2025"); r24 = next(x for x in risk_rows if x["period"] == "2024")
z = lambda x: 6.56 * (n(x, "current_assets") - n(x, "current_liabilities")) / n(x, "total_assets") + 3.26 * n(x, "retained_earnings") / n(x, "total_assets") + 6.72 * n(x, "operating_income") / n(x, "total_assets") + 1.05 * n(x, "total_equity") / n(x, "total_liabilities")
check("Altman Z'' 2025 = hand calculation", close(years["2025"]["altman"]["value"], round(z(r25), 4), 0.0006), years.get("2025", {}).get("altman"))
check("Altman Z'' 2024 = hand calculation", close(years["2024"]["altman"]["value"], round(z(r24), 4), 0.0006))
cr = next(x for x in years["2025"]["ratios"] if x["id"] == "current_ratio")["value"]; check("current ratio = 950000/620000", close(cr, 950000 / 620000, 0.0006))
check("zone safe", years["2025"]["altman"]["zone"] == "safe")

# CSV upload for every module (compute must be available)
for m in MODS:
    st, r = call("PUT", f"/datasets/{m}", {"filename": f"{m}.csv", "contentBase64": b64(REPO / SRC[m])}); ok1 = st == 200 and r.get("saved")
    st2, c = call("POST", f"/compute/{m}"); check(f"CSV upload + compute: {m}", ok1 and st2 == 200 and c.get("available", True) is not False, (r, c if not ok1 else ""))
# Excel upload (risk sheet) gives the same Z''
st, r = call("PUT", "/datasets/risk", {"filename": "BIAP_SMB_templates.xlsx", "contentBase64": b64(REPO / "docs/smb/samples/BIAP_SMB_templates.xlsx")}); check("Excel upload saved", st == 200 and r.get("saved"), r)
st, c = call("POST", "/compute/risk"); check("Excel result = CSV result", st == 200 and close(next(y for y in c["years"] if y["period"] == "2025")["altman"]["value"], round(z(r25), 4), 0.0006))
# KPI hand check
k = csvrows(SRC["kpi"]); st, c = call("POST", "/compute/kpi"); p = c["periods"]
check("KPI margin = (rev-costs)/rev", all(close(p[i]["marginPct"], round((float(k[i]["revenue"]) - float(k[i]["costs"])) / float(k[i]["revenue"]) * 100, 2), 0.011) for i in range(3)))
check("KPI growth month 2", close(p[1]["growthPct"], round((float(k[1]["revenue"]) / float(k[0]["revenue"]) - 1) * 100, 2), 0.011))
# PDF: extract proposes, saves nothing, needs confirmation
call("DELETE", "/datasets/risk")
st, pdf = call("POST", "/pdf/extract", {"contentBase64": b64(REPO / "docs/smb/samples/sample_accounts_2025.pdf")})
check("PDF: 12 figures proposed, confirmation required", st == 200 and len(pdf.get("fields", {})) == 12 and pdf.get("confirmationRequired") is True, pdf.get("stillMissing"))
check("PDF: nothing saved before confirmation", call("GET", "/datasets/risk")[0] == 404)
row = {k_: str(v["value"]) for k_, v in pdf["fields"].items()}; row.update({"period": "2025", "currency": "NOK"})
check("PDF: refused without confirmation", call("PUT", "/datasets/risk", {"rows": [row], "source": "pdf"})[0] == 422)
st, r = call("PUT", "/datasets/risk", {"rows": [row], "source": "pdf", "confirmed": True}); check("PDF: saved after confirmation", st == 200 and r.get("saved"), r)
st, c = call("POST", "/compute/risk"); check("PDF figures give Z'' 3.2133", st == 200 and close(c["years"][0]["altman"]["value"], 3.2133, 0.0006))
# persistence + edit + replace-not-append + duplicates
st, g = call("GET", "/datasets/risk"); check("saved rows come back for editing", st == 200 and len(g["rows"]) == 1 and g.get("savedAt"))
edited = dict(g["rows"][0]); edited["revenue"] = "3500000"
st, r = call("PUT", "/datasets/risk", {"rows": [edited], "source": "manual"}); st2, g2 = call("GET", "/datasets/risk"); check("edit replaces, does not append", st == 200 and len(g2["rows"]) == 1 and float(g2["rows"][0]["revenue"]) == 3500000)
st, r = call("PUT", "/datasets/risk", {"rows": [edited, edited], "source": "manual"}); check("duplicate rows are refused", st == 422 or not r.get("ok", True) or not r.get("saved"), r)
# demo, export, accounting
for m in MODS:
    st, d = call("GET", f"/demo/{m}"); check(f"demo rows: {m}", st == 200 and len(d.get("rows", [])) >= 1)
for m in MODS: call("PUT", f"/datasets/{m}", {"filename": f"{m}.csv", "contentBase64": b64(REPO / SRC[m])})
st, x = call("POST", "/export/xlsx"); ok = False
if st == 200:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(base64.b64decode(x["contentBase64"]))); ok = len(wb.sheetnames) >= 10 and sum(len(ws._charts) for ws in wb.worksheets) >= 8
check("Excel export: sheets and charts", ok, st)
st, cn = call("GET", "/connections"); rows = {c_["provider"]: c_ for c_ in cn.get("connections", [])}
check("four accounting providers listed", {"tripletex", "fiken", "fortnox", "e-conomic"} <= set(rows) or {"tripletex", "fiken", "fortnox", "economic"} <= set(rows), list(rows))
print("ACCOUNTING (live connection NOT simulated):", {p: ("connected" if c_["connected"] else "configured" if c_["configured"] else "missing: " + ", ".join(c_.get("credentialsMissing", []))) for p, c_ in rows.items()})
# ---- Basic Mode, company profile currency, shared data, Improve analysis, sample data kept apart
BASIC = {"kpi": ["period", "revenue", "costs"], "risk": ["period", "current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity"],
         "pricing": ["product", "price", "quantity", "unit_cost"], "unit_economics": ["period", "revenue", "active_customers", "marketing_spend", "new_customers"],
         "campaign": ["channel", "spend", "revenue"], "governance": ["kpi_name", "current_value", "target"], "journey": ["stage", "users"], "voc": ["theme", "score"],
         "behavior": ["cohort", "period_offset", "active_users"]}
for m in MODS: call("DELETE", f"/datasets/{m}")
check("profile: currency saved", call("PUT", "/profile", {"currency": "NOK", "market": "NO"})[0] == 200 and call("GET", "/profile")[1]["profile"]["currency"] == "NOK")
check("profile: bad currency refused", call("PUT", "/profile", {"currency": "XXX"})[0] == 422)
for m in MODS:
    rows = [{k: v for k, v in r.items() if k in BASIC[m]} for r in csvrows(SRC[m])]
    st, r = call("PUT", f"/datasets/{m}", {"rows": rows, "source": "manual"}); st2, c = call("POST", f"/compute/{m}")
    check(f"Basic Mode saves and computes: {m}", st == 200 and r.get("saved") and st2 == 200 and c.get("available", True) is not False and "improve" in c, (r, c))
st, c = call("POST", "/compute/risk"); check("Basic risk: Z'' 2025 = 3.2133 (currency from profile)", st == 200 and close(next(y for y in c["years"] if y["period"] == "2025")["altman"]["value"], 3.2133, 0.0006))
st, c = call("POST", "/compute/campaign"); ch = {x["channel"]: x for x in c["channels"]}
rows_c = csvrows(SRC["campaign"]); g = next(iter(ch)); sp = sum(float(r["spend"]) for r in rows_c if r["channel"] == g); rv = sum(float(r["revenue"]) for r in rows_c if r["channel"] == g)
check("Basic campaign: ROAS = revenue / spend, no CPC/CTR invented", close(ch[g]["roas"], rv / sp, 0.001) and ch[g]["cpc"] is None and ch[g]["ctrPct"] is None and ch[g]["cpm"] is None)
check("Basic campaign: Improve analysis names the missing fields", {"clicks", "impressions", "conversions"} <= {i["field"] for i in c["improve"]})
st, u = call("POST", "/compute/unit_economics"); mm = {x["id"]: x["value"] for x in u["metrics"]}
check("Basic unit economics: CAC and ARPU only, LTV empty", mm["cac"] is not None and mm["arpu"] is not None and mm["ltv"] is None)
kr = csvrows(SRC["kpi"])
st, sg = call("GET", "/suggestions/unit_economics?period=" + kr[0]["period"])
check("KPI revenue is suggested with its source and period", st == 200 and sg["suggestions"] and sg["suggestions"][0]["from"] == "kpi" and close(sg["suggestions"][0]["value"], float(kr[0]["revenue"]), 0.01) and sg["suggestions"][0]["fromPeriod"] == kr[0]["period"], sg)
check("no suggestion when no saved value matches", call("GET", "/suggestions/unit_economics?period=1999-01")[1]["suggestions"] == [])
# sample is refused over real data, and replaces nothing real
st, r = call("PUT", "/datasets/kpi", {"rows": kr[:2], "source": "demo"}); check("sample over real data refused (409)", st == 409, r)
call("DELETE", "/datasets/kpi")
st, r = call("PUT", "/datasets/kpi", {"rows": kr, "source": "demo"}); st2, c = call("POST", "/compute/kpi")
check("sample data is flagged as sample", st == 200 and r.get("saved") and c.get("sample") is True)
check("sample is never offered to real data", call("GET", "/suggestions/unit_economics?period=" + kr[0]["period"])[1]["suggestions"] == [])

# ---- v0.3.33: insights, dashboard, advisor, scenario, workspaces, currency lock, Excel dashboard
for m in MODS: call("DELETE", f"/datasets/{m}")
call("PUT", "/profile", {"currency": "NOK"})
for m in MODS: call("PUT", f"/datasets/{m}", {"filename": f"{m}.csv", "contentBase64": b64(REPO / SRC[m])})
st, w = call("GET", "/workspaces"); ws = {x["id"]: x for x in w.get("workspaces", [])}
check("workspaces: markets and smb allowed, research refused for this user", st == 200 and ws["markets"]["allowed"] and ws["smb"]["allowed"] and not ws["research"]["allowed"], w)
st, d = call("GET", "/dashboard"); t = d.get("tiles", {})
kr = csvrows(SRC["kpi"]); check("dashboard: revenue tile is the latest KPI revenue", st == 200 and close(t["revenue"]["value"], float(kr[-1]["revenue"]), 0.01) and t["revenue"]["period"] == kr[-1]["period"], t.get("revenue"))
call("DELETE", "/datasets/risk"); st, d2 = call("GET", "/dashboard")
check("dashboard: missing data is null with a reason, never 0", d2["tiles"]["liquidity"]["value"] is None and d2["tiles"]["liquidity"]["reason"] and d2["tiles"]["health"]["value"] is None)
call("PUT", "/datasets/risk", {"filename": "risk.csv", "contentBase64": b64(REPO / SRC["risk"])})
for m in MODS:
    st, i = call("GET", f"/insights/{m}")
    ok = st == 200 and i.get("available") and all(k in i for k in ("executiveSummary", "keyFindings", "positive", "risks", "periodComparison", "actions", "missingInformation", "improve"))
    check(f"insights: all sections for {m}", ok, i if not ok else "")
st, i = call("GET", "/insights/risk"); txt = json.dumps(i).lower()
check("insights: Z'' safe zone is not called a guarantee", "guarantee" in txt and "not a guarantee" in txt)
st, a = call("GET", "/advisor"); check("advisor: nine modules, forecast withheld (3 months), estimates labelled", st == 200 and len(a["modulesUsed"]) == 9 and not a["forecast"]["available"] and any(x["basis"] == "estimated" for x in a["metrics"]))
before = call("GET", "/datasets/kpi")[1]
st, sc = call("POST", "/scenario", {"changes": {"priceChangePct": 10}})
check("scenario: labelled Simulation, assumptions listed", st == 200 and sc.get("simulation") is True and "Simulation" in sc.get("label", "") and sc.get("assumptions"), sc)
check("scenario: saved data unchanged", call("GET", "/datasets/kpi")[1] == before)
check("scenario: nonsense refused", call("POST", "/scenario", {"changes": {"priceChangePct": -100}})[0] == 422)
st, r = call("PUT", "/profile", {"currency": "EUR"})
check("currency change with saved data needs a decision (409), nothing changed", st == 409 and r.get("needsDecision") and call("GET", "/profile")[1]["profile"]["currency"] == "NOK", r)
st, r = call("PUT", "/profile", {"currency": "EUR", "currencyAction": "convert"}); check("convert without a rate refused", st == 422)
st, r = call("PUT", "/profile", {"currency": "EUR", "currencyAction": "convert", "rate": 0.1})
k2 = call("GET", "/datasets/kpi")[1]; check("convert uses only the typed rate (revenue x 0.1, customers untouched)", st == 200 and close(float(k2["rows"][0]["revenue"]), round(float(kr[0]["revenue"]) * 0.1, 2), 0.01) and float(k2["rows"][0]["customers"]) == float(kr[0]["customers"]), k2["rows"][0])
check("new currencies accepted (ISK)", call("PUT", "/profile", {"currency": "ISK", "currencyAction": "relabel"})[0] == 200)
st, x = call("POST", "/export/xlsx"); ok = False
if st == 200:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(base64.b64decode(x["contentBase64"]))); ok = wb.sheetnames[0] == "Executive Dashboard" and sum(len(w_._charts) for w_ in wb.worksheets) >= 8
check("Excel: Executive Dashboard first sheet, charts present", ok)
call("PUT", "/profile", {"currency": "NOK", "currencyAction": "relabel"})
check("unverified accounting systems listed as Not connected", all(o["status"] == "Not connected" for o in call("GET", "/connections")[1].get("notConnectedSystems", [])) and call("GET", "/connections")[1].get("notConnectedSystems"))

for m in MODS: call("DELETE", f"/datasets/{m}")
print(f"{sum(results)}/{len(results)} checks passed"); sys.exit(0 if all(results) else 1)
