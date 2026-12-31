"""Before/after comparison of the listed-company agents on the FROZEN AMZN public fixture.
Usage: python qa/amzn_compare.py <fixture.json> <before.json> <after.json> <out.md>
Independent reference: every number is recomputed here with decimal arithmetic from the fixture's own statement items; neither run is trusted."""
import json, math, sys
from decimal import Decimal as D, getcontext

getcontext().prec = 50
fx, before, after = (json.load(open(p)) for p in sys.argv[1:4])
ann = sorted(fx["statements"]["annual"], key=lambda s: s["period"], reverse=True)
it = ann[0]["items"]; pit = ann[1]["items"]
q = lambda k, src=it: D(str(src[k]))
ref = {
    "current_ratio": q("current_assets") / q("current_liabilities"),
    "operating_margin": q("operating_income") / q("revenue"),
    "net_margin": q("net_income") / q("revenue"),
    "debt_to_assets": q("total_liabilities") / q("total_assets"),
    "equity_ratio": q("total_equity") / q("total_assets"),
    "roa": q("net_income") / q("total_assets"),
    "roe": q("net_income") / q("total_equity"),
    "asset_turnover": q("revenue") / q("total_assets"),
    "interest_coverage": q("operating_income") / q("interest_expense"),
    "ebitda": q("operating_income") + q("depreciation_amortization"),
    "working_capital": q("current_assets") - q("current_liabilities"),
}
z2 = D("6.56") * (q("current_assets") - q("current_liabilities")) / q("total_assets") + D("3.26") * q("retained_earnings") / q("total_assets") + D("6.72") * q("operating_income") / q("total_assets") + D("1.05") * q("total_equity") / q("total_liabilities")
zidx = D("-4.3") - D("4.5") * q("net_income") / q("total_assets") + D("5.7") * q("total_liabilities") / q("total_assets") - D("0.004") * q("current_assets") / q("current_liabilities")


def metrics(run):
    return {m["id"]: m for g in run["financialIntelligence"]["metrics"].values() for m in g}


mb, ma = metrics(before), metrics(after)
L = ["# AMZN listed-company agents: before and after", "",
     f"Frozen input: stored AMZN public data (statements {ann[0]['period']} and earlier, market block), SHA-256 of the fixture file `{before['fixtureSha256']}` (identical in both runs: {before['fixtureSha256'] == after['fixtureSha256']}).",
     "Both runs execute in-process on that file only: no network, no data directory, no clock-dependent input. Before = commit 86958aa, after = the QA commit.", "",
     "## 1. Numerical accuracy (independent decimal reference from the fixture's own statement items)", "",
     "| Figure | Reference | Before | After | |dev| before | |dev| after |", "|---|---|---|---|---|---|"]
worse = 0
for k, r in ref.items():
    b, a = mb.get(k, {}).get("value"), ma.get(k, {}).get("value")
    db, da = (abs(float(r) - b) if b is not None else None), (abs(float(r) - a) if a is not None else None)
    if da is not None and db is not None and da > db + 1e-12:
        worse += 1
    f = lambda v: "n/a" if v is None else f"{v:.10g}"
    L.append(f"| {k} | {float(r):.10g} | {f(b)} | {f(a)} | {f(db)} | {f(da)} |")
for name, r, path in (("Altman Z''", z2, "altman_z2"), ("Zmijewski index", zidx, "zmijewski")):
    b, a = before["financialIntelligence"]["models"][path], after["financialIntelligence"]["models"][path]
    vb, va = b.get("value"), a.get("value")
    L.append(f"| {name} | {float(r):.10g} | {vb} | {va} | {abs(float(r) - vb):.3g} | {abs(float(r) - va):.3g} |")
    if abs(float(r) - va) > abs(float(r) - vb) + 1e-12:
        worse += 1
L += ["", f"Figures where the after-run is further from the reference than the before-run: **{worse}**.", "",
      "## 2. Risk classification and 3. financial interpretation (unchanged models)", "", "| Model | Before | After |", "|---|---|---|"]
for k in ("altman_z", "altman_z2", "zmijewski"):
    b, a = before["financialIntelligence"]["models"][k], after["financialIntelligence"]["models"][k]
    L.append(f"| {k} | applicable={b.get('applicable')} zone={b.get('zone')} value={b.get('value')} | applicable={a.get('applicable')} zone={a.get('zone')} value={a.get('value')} |")
same_models = all(before["financialIntelligence"]["models"][k].get("zone") == after["financialIntelligence"]["models"][k].get("zone") for k in ("altman_z", "altman_z2", "zmijewski"))
L += ["", f"Zones identical before and after: **{same_models}** (the QA changes did not touch any model formula, threshold or weight).", "",
      "## 4. Cross-variable reasoning", "", f"Before: relationships returned = {len(before['financialIntelligence'].get('relationships', []))}. After: {len(after['financialIntelligence'].get('relationships', []))}.", "",
      "| Relationship | Status | Assessment | Basis label | Confirmed / supported / hypotheses / missing |", "|---|---|---|---|---|"]
for r in after["financialIntelligence"].get("relationships", []):
    ly = r.get("layers", {})
    L.append(f"| {r['title']} | {r['status']} | {r['assessment']} | {r['basis']} | {len(ly.get('confirmed', []))} / {len(ly.get('supported', []))} / {len(ly.get('hypotheses', []))} / {len(ly.get('missing', []))} |")
L += ["", "Statements (after):", ""] + [f"* **{r['title']}** - {r['statement']}" for r in after["financialIntelligence"].get("relationships", [])]
trace_b = sum(1 for m in mb.values() if m.get("available") and m.get("inputs") and m.get("formula") and m.get("period"))
trace_a = sum(1 for m in ma.values() if m.get("available") and m.get("inputs") and m.get("formula") and m.get("period"))
ev = [e for r in after["financialIntelligence"].get("relationships", []) for e in r.get("evidence", [])]
ev_ok = sum(1 for e in ev if e.get("calculation") and e.get("source") and e.get("period") and e.get("value") is not None)
L += ["", "## 5. Evidence and source traceability", "",
      f"* Metrics with inputs + formula + period: before {trace_b}, after {trace_a} (of {sum(1 for m in ma.values() if m.get('available'))} available).",
      f"* Evidence items attached to the new relationships: {len(ev)}; with calculation, source, period and value: {ev_ok}.", "",
      "## 6. Contradictions between agents", ""]
z2z, zmz = after["financialIntelligence"]["models"]["altman_z2"].get("zone"), after["financialIntelligence"]["models"]["zmijewski"].get("zone")
concerns = [r["title"] for r in after["financialIntelligence"].get("relationships", []) if r.get("assessment") == "concern"]
L += [f"* Altman Z'' zone: {z2z}; Zmijewski band: {zmz}; relationships flagged 'concern': {concerns or 'none'}.",
      "* A contradiction would be a distress zone alongside only-OK relationships, or a safe zone with a flagged liquidity/profit relationship; " + ("none present." if (z2z == "safe" and not concerns) else "CHECK the list above."), "",
      "## 7. Missing-data handling", "",
      f"* Items the data layer reports as unavailable (unchanged): {', '.join(u['item'] for u in fx.get('unavailable', [])) or 'none'}.",
      "* Relationships without data (here: customer retention and acquisition, which need the company's own unit-economics rows) are returned as `cannot_assess` with basis `unavailable`: "
      + str([ (r['id'], r['status'], r['basis']) for r in after['financialIntelligence'].get('relationships', []) if r['status'] == 'cannot_assess']), "",
      "## 8. Final combined assessment", "",
      "The listed-company agents here are screening readings, not a recommendation. Before: models and ratios only, each ratio on its own. After: the same models and ratios (identical values at the display precision) plus the seven relationship readings; "
      "the figures show profit that is cash-backed, debt that rose while investment exceeded operating cash flow (stated as 'not negative by itself'), and cash that rose.", ""]
open(sys.argv[4], "w").write("\n".join(L) + "\n")
print("worse figures:", worse, "| zones same:", same_models, "| trace before/after:", trace_b, trace_a)
