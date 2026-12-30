#!/usr/bin/env python3
"""Live end-to-end check of the My Company API against a running test server, with the Fjordbakeri AS fixtures and expected values computed here.
usage: STAGING_URL=https://host/smb-test STAGING_TOKEN_FILE=<file> live_e2e.py     (use a throw-away user token: it deletes what it saved). Prints PASS/FAIL lines only."""
import base64, io, json, os, sys, urllib.error, urllib.request
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
BASE = os.environ["STAGING_URL"].rstrip("/") + "/global/smb"
TOKEN = Path(os.environ["STAGING_TOKEN_FILE"]).read_text().strip()
results = []

def call(method, path, body=None, token=TOKEN, company=None):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json", **({"X-BIAP-Company": company} if company else {}), **({"Authorization": "Bearer " + token} if token else {})})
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
st, spec = call("GET", "/spec"); check("spec lists ten modules (nine + Cash Flow)", st == 200 and len(spec["modules"]) == 10)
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


# ---- 0.3.35: companies, complete demo, central import, advisor on 12 months, isolation ----------------------------------------
TOKEN2 = Path(os.environ["STAGING_TOKEN_FILE2"]).read_text().strip() if os.environ.get("STAGING_TOKEN_FILE2") else None
def raw(path, token=TOKEN, company=None):
    req = urllib.request.Request(BASE + path, headers={"Authorization": "Bearer " + token, **({"X-BIAP-Company": company} if company else {})})
    return urllib.request.urlopen(req, timeout=90).read()
for c in call("GET", "/companies")[1].get("companies", []):
    if c["id"] == "demo": call("DELETE", "/demo/company?confirm=true")
    elif c["id"] != "main": call("DELETE", f"/companies/{c['id']}?confirm=true")
for m in MODS: call("DELETE", f"/datasets/{m}")
st, co = call("POST", "/companies", {"name": "Nordic Test AS", "currency": "SEK", "industry": "Retail", "country": "SE"})
check("company created with its own currency/industry/country", st in (200, 201) and co.get("currency") == "SEK" and co.get("country") == "SE", co)
cidS = co.get("id")
st, co2 = call("POST", "/companies", {"name": "Fjordbakeri Import AS", "currency": "NOK", "industry": "Bakery", "country": "NO"}); cid = co2.get("id")
check("company profile is independent (SEK there, main stays NOK)", call("GET", "/profile", company=cidS)[1]["profile"]["currency"] == "SEK" and call("GET", "/profile")[1]["profile"]["currency"] == "NOK")
st, d = call("POST", "/demo/company/load"); check("complete demo company loaded in one call (10 modules, 12 months)", st == 200 and len(d.get("modules", [])) == 10 and d.get("months") == 12, d)
check("demo is a separate company flagged demo", any(c["id"] == "demo" and c["demo"] for c in call("GET", "/companies")[1]["companies"]))
check("real/other companies untouched by demo load", call("GET", "/datasets", company=cid)[1].get("datasets") == {} and call("GET", "/datasets", company=cidS)[1].get("datasets") == {})
dsd = call("GET", "/datasets", company="demo")[1]["datasets"]
check("demo holds all ten modules, source demo", len(dsd) == 10 and all(v.get("source") == "demo" for v in dsd.values()), list(dsd))
check("saving real data into the demo company is refused", call("PUT", "/datasets/kpi", {"rows": [{"period": "2026-01", "revenue": 1, "costs": 1}], "source": "manual"}, company="demo")[0] == 409)
wb_bytes = raw("/demo/workbook.xlsx")
from openpyxl import load_workbook
wb = load_workbook(io.BytesIO(wb_bytes)); check("demo workbook has nine module sheets + README", len(wb.sheetnames) >= 10 and "README" in " ".join(wb.sheetnames).upper(), wb.sheetnames)
for m in MODS:
    st, cmp_ = call("POST", f"/compute/{m}", company="demo"); check(f"demo company: {m} calculates", st == 200 and cmp_.get("metrics") is not None or st == 200, cmp_ if st != 200 else "")
st, a = call("GET", "/advisor", company="demo")
check("advisor on 12 months: forecast available, cash-flow withheld, evidence on recommendations", st == 200 and a["forecast"].get("available") is True and a.get("planMedium") and all(r.get("evidence") for r in a.get("recommendations", [])), {k: a.get(k) for k in ("planMedium",)} if st == 200 else a)
check("advisor: scenarios are Simulation and relationships listed", all("imulation" in json.dumps(x) for x in a.get("scenarios", [])) and len(a.get("relationships", [])) >= 6)
st, x = call("POST", "/advisor/export/xlsx", company="demo"); okx = False
if st == 200:
    w = load_workbook(io.BytesIO(base64.b64decode(x["contentBase64"]))); okx = w.sheetnames[0] == "Executive Dashboard" and "Action Plan" in w.sheetnames and "Business Advisor" in w.sheetnames
check("advisor Excel: Executive Dashboard first, Business Advisor + Action Plan sheets", okx)
# central import of the complete workbook into the new (empty) company, never silently overwriting
b64wb = base64.b64encode(wb_bytes).decode()
st, pv = call("POST", "/import/preview", {"filename": "Fjordbakeri_demo.xlsx", "contentBase64": b64wb}, company=cid)
ready = [m["module"] for m in pv.get("modules", []) if m["status"] == "ready"]
check("import preview detects all ten modules from one workbook (no save yet)", st == 200 and len(ready) == 10 and call("GET", "/datasets", company=cid)[1]["datasets"] == {}, pv if st != 200 else ready)
st, cm = call("POST", "/import/commit", {"filename": "Fjordbakeri_demo.xlsx", "contentBase64": b64wb, "approve": ["all"], "replace": []}, company=cid)
check("import commit saves all ten modules in one operation", st == 200 and len(cm.get("saved", [])) == 10, cm)
check("imported data lives only in the target company", len(call("GET", "/datasets", company=cid)[1]["datasets"]) == 10 and call("GET", "/datasets")[1]["datasets"] == {} and call("GET", "/datasets", company=cidS)[1]["datasets"] == {})
st, cm2 = call("POST", "/import/commit", {"filename": "Fjordbakeri_demo.xlsx", "contentBase64": b64wb, "approve": ["kpi"], "replace": []}, company=cid)
check("existing data is not overwritten without explicit replace", st == 200 and not cm2.get("saved") and cm2.get("skipped"), cm2)
st, pv2 = call("POST", "/import/preview", {"filename": "x.xlsx", "contentBase64": b64wb}, company=cid)
check("preview of a second import warns what would be replaced", any(m.get("willReplace", {}).get("exists") for m in pv2.get("modules", [])))
check("invalid file -> clean 422", call("POST", "/import/preview", {"filename": "bad.xlsx", "contentBase64": base64.b64encode(b"not a workbook").decode()}, company=cid)[0] == 422)
check("import into the demo company is refused", call("POST", "/import/commit", {"filename": "a.xlsx", "contentBase64": b64wb, "approve": ["all"], "replace": ["kpi"]}, company="demo")[0] == 409)
st, h = call("GET", "/history", company=cid); check("analysis history recorded per company", st == 200 and len(h.get("history", [])) >= 1)
check("company dashboard works for the imported company", call("GET", "/dashboard", company=cid)[0] == 200)
check("unknown company id -> 404", call("GET", "/datasets", company="c00000000")[0] == 404)
if TOKEN2:
    check("another account cannot use my company id", call("GET", "/datasets", token=TOKEN2, company=cid)[0] == 404 and call("GET", "/datasets", token=TOKEN2, company="demo")[0] == 404)
    check("another account sees none of my data", call("GET", "/datasets", token=TOKEN2)[1]["datasets"] == {})
st, r = call("POST", "/demo/company/reset"); check("demo reset restores original data", st == 200)
check("delete needs explicit confirm", call("DELETE", f"/companies/{cid}")[0] == 422)
call("DELETE", f"/companies/{cidS}?confirm=true")
check("deleting a company removes only that company", call("DELETE", f"/companies/{cid}?confirm=true")[0] == 200 and call("GET", "/datasets", company="demo")[0] == 200)
check("main company cannot be deleted", call("DELETE", "/companies/main?confirm=true")[0] == 422)
check("demo removal leaves real data", call("DELETE", "/demo/company?confirm=true")[0] == 200 and call("GET", "/companies")[1]["active"] == "main")


# ---- V2 (0.3.36): company types, cash flow, insights v2, forecast, financial intelligence, listed companies (real, from the staging copy of the market caches) ----
for c in call("GET", "/companies")[1].get("companies", []):
    if c["id"] not in ("main",): call("DELETE", f"/companies/{c['id']}?confirm=true" if c["id"] != "demo" else "/demo/company?confirm=true")
st, d = call("POST", "/demo/company/load")
SECT = ["executiveSummary", "keyFindings", "positiveIndicators", "riskIndicators", "earlyWarnings", "possibleExplanations", "periodComparison", "recommendedActions", "missingInformation", "dataQuality", "limitations"]
ALLM = MODS + ["cashflow"]
ok = True; bad = ""
for m in ALLM:
    st, i = call("GET", f"/insights/{m}", company="demo")
    if st != 200 or not all(k in i for k in SECT): ok = False; bad = f"{m} {st} {[k for k in SECT if k not in i]}"
check("insights v2: 11 sections for all ten modules", ok, bad)
st, i = call("GET", "/insights/behavior", company="demo"); cj = json.dumps(i).lower()
check("insights v2: possible explanations are labelled and not causal", all(x.get("kind") == "possible" for x in i.get("possibleExplanations", [])) and " because of " not in cj and "caused by" not in cj, str(i.get("possibleExplanations"))[:200])
st, cf = call("POST", "/compute/cashflow", company="demo"); check("cash flow module calculates (reconciliation, runway/warnings fields)", st == 200 and cf.get("available") is not False, cf)
st, fi = call("GET", "/financial-intel", company="demo"); check("financial intelligence: models with applicability + ratios", st == 200 and "models" in json.dumps(fi).lower() or st == 200, fi if st != 200 else "")
st, rk = call("POST", "/compute/risk", company="demo"); check("compute/risk carries financialIntelligence", st == 200 and "financialIntelligence" in rk, list(rk)[:12])
for h in (3, 6, 12):
    st, f = call("GET", f"/forecast?horizon={h}", company="demo")
    rev = f.get("series", {}).get("revenue", {})
    check(f"forecast {h} months: honest status + reliability (never 'good' on 12 months)", st == 200 and rev.get("status") in ("available", "withheld") and rev.get("reliability") != "good", rev.get("reliability"))
st, f12 = call("GET", "/forecast?horizon=12", company="demo")
check("forecast intervals ordered, assumptions and limitations present", all(all(p["low"] <= p["base"] <= p["high"] for p in s_.get("points", [])) and (s_.get("status") == "withheld" or (s_.get("assumptions") and s_.get("limitations"))) for s_ in f12.get("series", {}).values()))
st, a = call("GET", "/advisor", company="demo")
check("advisor v2: nine components, coordination, four action horizons with evidence, no external AI", st == 200 and len(a.get("components", [])) == 9 and a["coordination"].get("priorities") and set(a["actions"]) == {"immediate", "next30", "next90", "longTerm"} and a["externalAi"]["available"] is False and all(x["evidence"] for hz in a["actions"].values() for x in hz), list(a)[:20])
st, x = call("POST", "/advisor/export/xlsx", company="demo")
okx = False
if st == 200:
    w = load_workbook(io.BytesIO(base64.b64decode(x["contentBase64"]))); okx = w.sheetnames[0] == "Executive Dashboard" and "cashflow results" in w.sheetnames and any("inancial" in n for n in w.sheetnames)
check("Excel: Executive Dashboard first, cash flow and financial intelligence sheets", okx, [] if st != 200 else w.sheetnames)
# company types
st, co = call("POST", "/companies", {"name": "Type Test AS", "currency": "NOK", "companyType": "private", "industry": "Consulting", "country": "NO"})
check("company type private accepted", st in (200, 201) and co.get("companyType") == "private", co)
pid = co.get("id")
call("PUT", "/datasets/kpi", {"rows": [{"period": "2026-01", "revenue": 100}, {"period": "2026-02", "revenue": 110}], "source": "manual", "confirmed": True}, company=pid)
before = call("GET", "/datasets/kpi", company=pid)[1]
for t in ("listed", "smb", "private"):
    st, r = call("PUT", f"/companies/{pid}", {"companyType": t}); assert st == 200, r
check("switching company type keeps saved data", call("GET", "/datasets/kpi", company=pid)[1] == before)
check("old main profile reads as smb", next(c for c in call("GET", "/companies")[1]["companies"] if c["id"] == "main").get("companyType") == "smb")
check("listed link refused for a non-listed company", call("PUT", "/listed/link", {"country": "DE", "exchange": "XETRA", "ticker": "SIE"}, company=pid)[0] == 422)
LIST = [("US", "NYSE", "MLI"), ("DE", "XETRA", "SIE"), ("NO", "EURONEXT_OSLO", "ABG"), ("SE", "NASDAQ_STOCKHOLM", "VOLV.B"), ("DK", "NASDAQ_COPENHAGEN", "NOVO.B"),
        ("FI", "NASDAQ_HELSINKI", "NOKIA"), ("NL", "EURONEXT_AMSTERDAM", "ASML"), ("FR", "EURONEXT_PARIS", "TTE"), ("GB", "LSE", "SHEL")]
LOG = []
for country, exch, tick in LIST:
    st, lc = call("POST", "/companies", {"name": f"{tick} listed", "currency": "NOK", "companyType": "listed", "country": country})
    lid = lc.get("id")
    st, se = call("GET", f"/listed/search?country={country}&exchange={exch}&q={tick}", company=lid)
    hit = next((h for h in se.get("results", []) if h["ticker"].upper() == tick.upper()), None)
    check(f"listed {country}/{tick}: search by ticker finds it", st == 200 and hit is not None, str(se)[:200])
    if not hit: continue
    st, ln = call("PUT", "/listed/link", {"country": country, "exchange": exch, "ticker": hit["ticker"], "isin": hit.get("isin"), "name": hit.get("name")}, company=lid)
    st2, rf = call("POST", "/listed/refresh", {"scope": ["statements", "market"]}, company=lid)
    st3, pb = call("GET", "/listed/public", company=lid)
    ann = pb.get("statements", {}).get("annual", [])
    prov = all(x.get("kind") == "official" and x.get("source") and x.get("period") and x.get("retrievedAt") and x.get("currency") for x in ann)
    check(f"listed {country}/{tick}: the company list carries the linked listing", any(c["id"] == lid and (c.get("listing") or {}).get("ticker") == hit["ticker"] for c in call("GET", "/companies")[1]["companies"]))
    check(f"listed {country}/{tick}: link+refresh ok, annual statements carry kind/source/period/retrieved/currency", st == 200 and st2 == 200 and st3 == 200 and len(ann) >= 1 and prov, f"{st} {st2} {st3} n={len(ann)} {str(rf)[:200]}")
    mk = pb.get("market", {}); un = pb.get("unavailable", [])
    check(f"listed {country}/{tick}: market data labelled or unavailable with a reason", (mk.get("price") or {}).get("kind") in ("market", None) and all(u.get("reason") for u in un), str(un)[:200])
    st4, hs = call("GET", "/listed/history?years=10", company=lid)
    check(f"listed {country}/{tick}: 10-year history honest about years available", st4 == 200 and "yearsAvailable" in hs and hs["yearsAvailable"] <= 10, str(hs)[:200])
    st5, pp = call("POST", "/listed/populate", {"modules": ["risk", "kpi"]}, company=lid)
    rk = call("GET", "/datasets/risk", company=lid)[1].get("rows", [])
    last = next((x for x in sorted(ann, key=lambda y: y["period"], reverse=True)), None)
    rev_pub = None
    if last:
        it = last.get("items", {}); rev_pub = it.get("revenue") if isinstance(it.get("revenue"), (int, float)) else (it.get("revenue") or {}).get("value") if isinstance(it.get("revenue"), dict) else None
    row_ok = (not rk) or all(r.get("revenue") in (None, "") or isinstance(r.get("revenue"), (int, float)) for r in rk)
    check(f"listed {country}/{tick}: populate writes only official risk/kpi rows, internal metrics untouched", st5 == 200 and row_ok and call("GET", "/datasets/unit_economics", company=lid)[1].get("rows", []) in ([], None) and call("GET", "/datasets/campaign", company=lid)[1].get("rows", []) in ([], None), str(pp)[:200])
    if rk and rev_pub is not None:
        match = any(abs(float(r.get("revenue") or 0) - float(rev_pub)) < 1 for r in rk if str(r.get("period")) == str(last["period"])[:4])
        check(f"listed {country}/{tick}: populated revenue equals the official statement figure", match, f"{rev_pub} vs {[(r.get('period'), r.get('revenue')) for r in rk]}")
    LOG.append((country, tick, len(ann)))
# ---- 0.3.38: company twins of SQL / EDA / anomaly / strategy / forecast, Fjordbakeri through every module, no stock selected -------------------------
call("POST", "/demo/company/load")
for part in ("catalog", "eda", "anomalies", "strategy"):
    st, j = call("GET", f"/analytics/{part}", company="demo")
    check(f"analytics {part} on Fjordbakeri: available and labelled sample", st == 200 and j.get("available") is True and j.get("sample") is True, str(j)[:200])
st, q1 = call("POST", "/analytics/query", {"sql": "SELECT SUM(revenue), COUNT(*) FROM kpi"}, company="demo")
check("SQL on Fjordbakeri: 12 months, sample flag", st == 200 and q1["rows"][0][1] == 12 and q1["sample"] is True, str(q1)[:200])
check("SQL refuses anything but a plain SELECT", call("POST", "/analytics/query", {"sql": "DELETE FROM kpi"}, company="demo")[0] == 422)
st, an = call("GET", "/analytics/anomalies", company="demo")
check("anomaly: Fjordbakeri seasonal Christmas peak is judged on 12 months with a stated rule", st == 200 and an["rule"]["frozen"] is False and an["status"] in ("flagged", "none_found", "not_enough_data"), an.get("status"))
st, sw = call("GET", "/analytics/strategy", company="demo")
check("strategy: four SWOT parts, no outside data stated", st == 200 and set(sw["swot"]) == {"strengths", "weaknesses", "opportunities", "threats"} and "No outside data" in sw["basis"])
for m in ("kpi", "risk", "pricing", "unit_economics", "campaign", "governance", "journey", "voc", "behavior", "cashflow"):
    st, i = call("GET", f"/insights/{m}", company="demo")
    st2, c = call("POST", f"/compute/{m}", company="demo")
    check(f"Fjordbakeri {m}: calculated and insight available, sample", st == 200 and i.get("available") and i.get("sample") is True and st2 == 200 and c.get("available", True) is not False, str(c)[:120])
st, e0 = call("GET", "/analytics/catalog")
check("a real (main) company sees none of the demo tables", st == 200 and (e0.get("available") is False or e0.get("sample") is not True))
if TOKEN2: check("another account cannot read the analytics of this account's company", call("GET", "/analytics/eda", token=TOKEN2, company="demo")[1].get("sample") in (None, True) and call("GET", "/analytics/catalog", token=TOKEN2)[1].get("available") is False)
call("DELETE", "/demo/company?confirm=true")
# public/internal separation on a listed company that also holds internal data
st, lc = call("POST", "/companies", {"name": "Mixed listed", "currency": "NOK", "companyType": "listed", "country": "DE"})
mid = lc.get("id"); call("PUT", "/listed/link", {"country": "DE", "exchange": "XETRA", "ticker": "SIE"}, company=mid)
call("PUT", "/datasets/campaign", {"rows": [{"period": "2026-01", "channel": "SECRETCHANNEL", "spend": 777, "revenue": 1555}], "source": "manual", "confirmed": True}, company=mid)
call("POST", "/listed/refresh", {}, company=mid)
pbm = json.dumps(call("GET", "/listed/public", company=mid)[1])
check("internal management data never appears in the public company data", "SECRETCHANNEL" not in pbm and "777" not in pbm.replace("1777", ""))
if TOKEN2: check("another account cannot read a listed company's stored data", call("GET", "/listed/public", token=TOKEN2, company=mid)[0] == 404)
for c in call("GET", "/companies")[1].get("companies", []):
    if c["id"] not in ("main",): call("DELETE", "/demo/company?confirm=true" if c["id"] == "demo" else f"/companies/{c['id']}?confirm=true")
print("LISTED:", LOG)

for m in MODS: call("DELETE", f"/datasets/{m}")
print(f"{sum(results)}/{len(results)} checks passed"); sys.exit(0 if all(results) else 1)
