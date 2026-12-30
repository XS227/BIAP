"""Complete fictional demo company "Fjordbakeri AS (Demo)": 12 consecutive months (2025-01 .. 2025-12) for all ten SMB modules.

Everything is generated deterministically (no randomness, no clock) from a handful of annual anchors, so the figures agree across modules and the
output is byte-stable. The annual anchors are the existing Fjordbakeri AS risk fixture (docs/smb/samples/risk.csv: revenue 3,400,000 NOK,
gross profit 1,500,000, EBIT 260,000 ...), which is the source of truth the monthly figures add up to:

* KPI revenue per month sums to the 2025 revenue of Financial Health; KPI costs sum to revenue minus EBIT.
* Unit economics revenue = KPI revenue (same month); its variable cost sums to revenue minus gross profit; its marketing spend = the campaign spend of
  that month; active customers roll forward month by month (start + new - churned); KPI customers = active at start + new.
* Pricing (no period column) covers the full year: sum(price x quantity) = 2025 revenue, sum(unit cost x quantity) = cost of goods.
* Cash flow chains month to month from the 2024 cash of Financial Health (220,000) to its 2025 cash (260,000); receipts = revenue, operating cash
  flow = revenue - costs - interest/tax, so the three routes to net change agree.
* Behaviour cohort sizes = new customers of that sign-up month; the journey ends in the same first-order count.

Built-in tensions the Business Advisor can find: Facebook ROAS below 1, a sourdough price rise that cost volume while the price/value score is the
lowest VOC theme, thin cash (about one month of costs), churn above target and a weak checkout step.

Nothing here is real. The data is flagged ``source = demo`` / ``sample`` when stored.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import datetime, timezone

from . import importer
from .fields import MODULES, ORDER

COMPANY_NAME = "Fjordbakeri AS (Demo)"
COMPANY_INDUSTRY = "Bakery / food production"
COMPANY_COUNTRY = "NO"
CURRENCY = "NOK"
YEAR = "2025"
MONTHS = [f"{YEAR}-{m:02d}" for m in range(1, 13)]
README_TEXT = ("Fjordbakeri AS (Demo) is a FICTIONAL Norwegian bakery and food producer. Every figure in this workbook is invented for demonstration. "
               "It covers 12 months (2025-01 to 2025-12) for all ten BIAP SMB modules, one sheet per module (sheet name = module id, header = field names). "
               "Amounts are in NOK excluding VAT. Import this workbook into a company in BIAP My Company, or use it as a template for your own figures.")

# ---------------------------------------------------------------- helpers
def _alloc(total: int, weights: list, step: int = 1) -> list:
    """Split ``total`` into len(weights) multiples of ``step`` proportional to the weights; the parts sum to exactly ``total`` (largest remainder)."""
    units = total // step
    s = float(sum(weights))
    raw = [units * w / s for w in weights]
    out = [int(x) for x in raw]
    for i in sorted(range(len(raw)), key=lambda i: (-(raw[i] - out[i]), i))[: units - sum(out)]:
        out[i] += 1
    return [o * step for o in out]


SEASON = [0.80, 0.78, 0.90, 1.04, 0.97, 0.98, 0.95, 0.97, 1.03, 1.06, 1.14, 1.38]          # Christmas peak, Easter in April, quiet January/February
ANNUAL = {"revenue": 3_400_000, "gross_profit": 1_500_000, "ebit": 260_000, "budget": 3_500_000, "marketing": 260_000}
CHANNELS = {   # share of monthly marketing spend, cost per click, click-through rate, conversion rate, average order value (NOK)
    "Google Ads": (0.42, 9.0, 0.045, 0.060, 640),
    "Instagram": (0.26, 6.5, 0.012, 0.028, 560),
    "Facebook": (0.26, 6.0, 0.009, 0.012, 480),
    "Email newsletter": (0.06, 2.5, 0.060, 0.050, 450),
}
FB_CVR = [0.016, 0.015, 0.015, 0.014, 0.013, 0.012, 0.012, 0.011, 0.010, 0.010, 0.009, 0.009]    # Facebook conversion decays all year
CHURN = [0.041, 0.034, 0.031, 0.029, 0.029, 0.030, 0.031, 0.029, 0.030, 0.029, 0.028, 0.031]
CAC = [820, 800, 780, 760, 770, 790, 800, 780, 750, 730, 700, 690]                                 # NOK per new customer
CURVE = [1.0, 0.76, 0.68, 0.63, 0.59, 0.56, 0.54, 0.52, 0.50, 0.49, 0.48, 0.47]
WIGGLE = [0.0, 0.01, -0.01, 0.02, 0.0, -0.02, 0.01, 0.0, -0.01, -0.02, -0.03, 0.0]


def _model() -> dict:
    rev = _alloc(ANNUAL["revenue"], SEASON, 100)
    cogs_total = ANNUAL["revenue"] - ANNUAL["gross_profit"]
    cogs = _alloc(cogs_total, [r * f for r, f in zip(rev, [1, 1, 1, 1, 1, 1, 1.01, 1.02, 1.03, 1.03, 1.02, 1.0])], 100)
    mkt = _alloc(ANNUAL["marketing"], [0.8, 0.7, 1.2, 1.3, 0.9, 0.7, 0.6, 0.8, 1.0, 1.3, 1.6, 2.1], 100)
    fixed_total = ANNUAL["revenue"] - ANNUAL["ebit"] - cogs_total - ANNUAL["marketing"]
    fixed = _alloc(fixed_total, [0.96, 0.96, 0.98, 1.0, 1.0, 1.02, 1.0, 1.0, 1.0, 1.02, 1.04, 1.10], 100)
    costs = [c + m + f for c, m, f in zip(cogs, mkt, fixed)]
    budget = _alloc(ANNUAL["budget"], [s * (0.97 + 0.006 * i) for i, s in enumerate(SEASON)], 1000)
    # campaign: per channel, spend split of the month's marketing (remainder to Google so the month sums exactly)
    camp = []
    for i, month in enumerate(MONTHS):
        names = list(CHANNELS)
        spend = {n: int(round(mkt[i] * CHANNELS[n][0], -2)) for n in names[1:]}
        spend["Google Ads"] = mkt[i] - sum(spend.values())
        for n in names:
            _, cpc, ctr, cvr, aov = CHANNELS[n]
            cvr = FB_CVR[i] if n == "Facebook" else cvr
            lift = SEASON[i] ** 0.5
            clicks = int(round(spend[n] / cpc))
            conv = int(round(clicks * cvr * (lift if n != "Facebook" else 1)))
            camp.append({"period": month, "channel": n, "spend": spend[n], "impressions": int(round(clicks / ctr)), "clicks": clicks,
                         "conversions": conv, "revenue": int(round(conv * aov * (0.94 + 0.06 * lift), -1))})
    new = [int(round(mkt[i] / CAC[i])) for i in range(12)]
    start, active, churned = 640, [], []
    for i in range(12):
        active.append(start)
        ch = int(round(start * CHURN[i]))
        churned.append(ch)
        start = start + new[i] - ch
    return {"rev": rev, "cogs": cogs, "mkt": mkt, "fixed": fixed, "costs": costs, "budget": budget, "camp": camp, "new": new, "active": active, "churned": churned}


def _pricing(rev_total: int, cogs_total: int) -> list:
    rows = []
    for price, qty, cost in ((54, 2000, 33), (56, 1900, 33), (59, 1750, 34), (62, 1650, 35), (65, 1500, 36), (68, 1200, 37)):      # one price rise per quarter-ish
        rows.append(("Sourdough loaf", price, qty, cost, 62))
    rows += [("Cardamom bun", 38, 14500, 21, 36), ("Croissant", 42, 9000, 23, 40), ("Rye bread", 58, 6000, 32, 55), ("Lunch sandwich", 89, 4800, 52, 92),
             ("Celebration cake", 495, 650, 280, 520), ("Christmas box", 695, 480, 390, 720), ("Breakfast subscription box", 349, 800, 195, 360)]
    rem = rev_total - sum(p * q for _, p, q, _, _ in rows)
    price = next(p for p in range(36, 61) if rem % p == 0)
    qty = rem // price
    cost = round((cogs_total - sum(c * q for _, _, q, c, _ in rows)) / qty, 2)
    rows.append(("Other bakery items", price, qty, cost, None))
    return [dict(zip(("product", "price", "quantity", "unit_cost", "competitor_price"), r)) for r in rows]


CASH_OPENING_2025 = 220_000      # = the 2024 cash of the Financial Health demo row
CASH_CLOSING_2025 = 260_000      # = the 2025 cash of the Financial Health demo row
INTEREST_TAX_WC = 80_000         # interest paid 38,000 + tax and working-capital movements 42,000 (annual)
CAPEX = 60_000                   # equipment (annual investing outflow)
LOAN_REPAID = 102_000            # principal repaid (debt service 140,000 - interest 38,000)
LOAN_RAISED = 22_000             # new loan in March


def _cashflow_rows(m: dict) -> list:
    """12 monthly cash flow rows that chain (opening = previous closing), reconcile three ways and end on the 2025 cash of Financial Health.

    Cash receipts are assumed equal to revenue of the month (no receivable timing in the demo); operating cash flow = revenue - costs - interest/tax/working
    capital. Annual: operating 260,000 - 80,000 = 180,000; investing -60,000; financing +22,000 - 102,000 = -80,000; net +40,000 = 260,000 - 220,000.
    """
    other = _alloc(INTEREST_TAX_WC, [1, 1, 1, 3, 1, 1, 1, 1, 1, 3, 1, 1], 100)
    capex = _alloc(CAPEX, [0, 0, 1, 0, 0, 0, 0, 2, 0, 0, 0, 0], 100)
    principal = _alloc(LOAN_REPAID, [1] * 12, 100)
    rows, opening = [], CASH_OPENING_2025
    for i, p in enumerate(MONTHS):
        proceeds = LOAN_RAISED if i == 2 else 0
        op = m["rev"][i] - m["costs"][i] - other[i]
        inv = -capex[i]
        fin = proceeds - principal[i]
        inflows = m["rev"][i] + proceeds
        outflows = m["costs"][i] + other[i] + capex[i] + principal[i]
        closing = opening + op + inv + fin
        rows.append({"period": p, "currency": CURRENCY, "opening_cash": opening, "cash_inflows": inflows, "cash_outflows": outflows,
                     "operating_cf": op, "investing_cf": inv, "financing_cf": fin, "closing_cash": closing})
        opening = closing
    return rows


def build_rows() -> dict:
    """-> {module: [row dict in field order]} for all ten modules. Pure and deterministic."""
    m = _model()
    cogs_total = ANNUAL["revenue"] - ANNUAL["gross_profit"]
    kpi = [{"period": p, "revenue": m["rev"][i], "costs": m["costs"][i], "customers": m["active"][i] + m["new"][i], "target_revenue": m["budget"][i]} for i, p in enumerate(MONTHS)]
    risk = [
        {"period": "2025", "currency": CURRENCY, "current_assets": 950000, "current_liabilities": 620000, "retained_earnings": 410000, "operating_income": 260000,
         "total_assets": 2100000, "total_liabilities": 1250000, "total_equity": 850000, "revenue": 3400000, "gross_profit": 1500000, "net_income": 190000,
         "interest_expense": 38000, "cash": 260000, "inventory": 180000, "debt_service": 140000},
        {"period": "2024", "currency": CURRENCY, "current_assets": 880000, "current_liabilities": 600000, "retained_earnings": 330000, "operating_income": 210000,
         "total_assets": 1980000, "total_liabilities": 1210000, "total_equity": 770000, "revenue": 3050000, "gross_profit": 1350000, "net_income": 150000,
         "interest_expense": 41000, "cash": 220000, "inventory": 170000, "debt_service": 140000}]
    ue = [{"period": p, "marketing_spend": m["mkt"][i], "new_customers": m["new"][i], "revenue": m["rev"][i], "active_customers": m["active"][i],
           "churned_customers": m["churned"][i], "variable_cost": m["cogs"][i]} for i, p in enumerate(MONTHS)]
    camp = m["camp"]
    behavior = []
    for i, p in enumerate(MONTHS):
        prev = None
        for k in range(0, 12 - i):
            v = m["new"][i] if k == 0 else int(round(m["new"][i] * max(0.2, CURVE[k] + WIGGLE[i])))
            v = v if prev is None else min(v, prev)
            behavior.append({"cohort": p, "period_offset": k, "active_users": v})
            prev = v
    new_total = sum(m["new"])
    clicks = sum(c["clicks"] for c in camp)
    visits = clicks + 18000
    product = int(round(visits * 0.24))
    checkout = int(round(new_total / 0.46))
    basket = int(round(checkout / 0.40))
    early = [r for r in behavior if r["period_offset"] == 3]
    base = sum(m["new"][: len(early)])
    repeat = int(round(new_total * sum(r["active_users"] for r in early) / base))
    journey = [{"stage_order": i + 1, "stage": s, "users": u} for i, (s, u) in enumerate(
        (("Website or shop visit", visits), ("Product or menu viewed", product), ("Added to basket", basket), ("Checkout started", checkout), ("First order paid", new_total), ("Still buying after 3 months", repeat)))]
    voc = [{"theme": t, "score": s, "responses": n, "scale_max": 5} for t, s, n in (
        ("Product quality", 4.7, 412), ("Freshness", 4.6, 405), ("Staff service", 4.5, 388), ("Packaging", 4.2, 301), ("Sustainability", 4.3, 276),
        ("Website and ordering", 3.9, 342), ("Opening hours", 3.8, 359), ("Delivery", 3.7, 214), ("Price and value", 3.3, 398))]
    wsum = sum(r["score"] * r["responses"] for r in voc) / sum(r["responses"] for r in voc)
    churn_avg = sum(m["churned"]) / sum(m["active"]) * 100
    cac = sum(m["mkt"]) / new_total
    roas = sum(c["revenue"] for c in camp) / sum(c["spend"] for c in camp)
    gov = [("Revenue vs budget", "Ingrid Solberg", 100, round(sum(m["rev"]) / sum(m["budget"]) * 100, 1), "%", "monthly", "higher_better"),
           ("Gross margin", "Henrik Dahl", 45, round(ANNUAL["gross_profit"] / ANNUAL["revenue"] * 100, 1), "%", "monthly", "higher_better"),
           ("EBIT margin", "Henrik Dahl", 8, round(ANNUAL["ebit"] / ANNUAL["revenue"] * 100, 1), "%", "quarterly", "higher_better"),
           ("Cash buffer", "Henrik Dahl", 1.5, round(260000 / (sum(m["costs"]) / 12), 1), "months of costs", "monthly", "higher_better"),
           ("Monthly customer churn", "Silje Moe", 2.5, round(churn_avg, 1), "%", "monthly", "lower_better"),
           ("Customer acquisition cost", "Marte Aasen", 700, round(cac), "NOK", "monthly", "lower_better"),
           ("Blended ROAS", "Marte Aasen", 3.5, round(roas, 1), "x", "monthly", "higher_better"),
           ("Customer satisfaction", "Silje Moe", 4.3, round(wsum, 1), "score", "quarterly", "higher_better"),
           ("Price and value score", "Silje Moe", 3.8, 3.3, "score", "quarterly", "higher_better"),
           ("Checkout completion", "Marte Aasen", 55, round(new_total / checkout * 100, 1), "%", "monthly", "higher_better"),
           ("Food waste", None, 5, 6.8, "%", "weekly", "lower_better")]
    governance = [dict(zip(("kpi_name", "owner", "target", "current_value", "unit", "cadence", "direction"), g)) for g in gov]
    cashflow = _cashflow_rows(m)
    rows = {"kpi": kpi, "risk": risk, "pricing": _pricing(ANNUAL["revenue"], cogs_total), "unit_economics": ue, "campaign": camp, "governance": governance,
            "journey": journey, "voc": voc, "behavior": behavior, "cashflow": cashflow}
    return {mod: [{c.name: r.get(c.name) for c in MODULES[mod].columns} for r in rows[mod]] for mod in ORDER}


def validated_rows() -> dict:
    """The rows exactly as the central importer stores them (same validation as any user file). Raises if a row fails."""
    out = {}
    for mod, rows in build_rows().items():
        res = importer.from_records(mod, rows, {"currency": CURRENCY} if mod == "risk" else None)
        if not res["ok"]:
            raise ValueError(f"demo company data for {mod} failed validation: {res['issues'][:3]} {res['missingColumns']}")
        out[mod] = res["rows"]
    return out


def csv_text(module: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([c.name for c in MODULES[module].columns])
    for r in build_rows()[module]:
        w.writerow(["" if r[c.name] is None else r[c.name] for c in MODULES[module].columns])
    return buf.getvalue()


def build_workbook() -> bytes:
    """One workbook, same layout as templates.xlsx_template (sheet = module id, header row = field names) plus a README sheet. Byte-stable."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    wb.remove(wb.active)
    fixed = datetime(2025, 12, 31, tzinfo=timezone.utc).replace(tzinfo=None)
    wb.properties.created = wb.properties.modified = fixed
    wb.properties.creator = "BIAP"
    data = build_rows()
    for mod in ORDER:
        ws = wb.create_sheet(mod[:31])
        cols = MODULES[mod].columns
        ws.append([c.name for c in cols])
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in data[mod]:
            ws.append([r[c.name] for c in cols])
        for i, c in enumerate(cols, start=1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = max(12, min(30, len(c.name) + 4))
        ws.freeze_panes = "A2"
    ws = wb.create_sheet("README")
    ws.append(["Fjordbakeri AS (Demo) - fictional sample company"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([README_TEXT])
    ws.column_dimensions["A"].width = 120
    ws.append([])
    ws.append(["Sheet", "Module", "Rows"])
    for mod in ORDER:
        ws.append([mod, MODULES[mod].en, len(data[mod])])
    raw = io.BytesIO()
    wb.save(raw)
    out = io.BytesIO()                                   # re-zip with fixed timestamps so the bytes never depend on the clock
    with zipfile.ZipFile(io.BytesIO(raw.getvalue())) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in sorted(zin.infolist(), key=lambda i: i.filename):
            zi = zipfile.ZipInfo(info.filename, date_time=(2025, 12, 31, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            body = zin.read(info.filename)
            if info.filename == "docProps/core.xml":          # openpyxl stamps dcterms:modified with now() inside save(): pin it too
                body = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)", rb"\g<1>2025-12-31T00:00:00Z\g<2>", body)
            zout.writestr(zi, body)
    return out.getvalue()


# ---------------------------------------------------------------- store operations (the demo company is just one more company: id "demo")
def exists(store, user_id: str) -> bool:
    from . import companies
    return any(c["id"] == companies.DEMO for c in companies.list_companies(store, user_id)["companies"])


def load(store, user_id: str) -> dict:
    """Creates the demo company if absent and (re)fills all ten modules with the original data. An existing demo company is replaced completely
    (datasets, history, connections); every other company of the user is untouched. -> {company, modules, months}."""
    from . import companies
    from .history import record_history
    if exists(store, user_id):
        key = companies.scope_key(user_id, companies.DEMO)
        path = store.path_for(key)
        for p in (path, path.with_name(path.name + ".bak")):
            p.unlink(missing_ok=True)
        store.put_profile(key, {"companyName": COMPANY_NAME, "currency": CURRENCY, "industry": COMPANY_INDUSTRY, "country": COMPANY_COUNTRY})
        entry = companies.get_company(store, user_id, companies.DEMO)
    else:
        entry = companies.create_company(store, user_id, name=COMPANY_NAME, currency=CURRENCY, industry=COMPANY_INDUSTRY, country=COMPANY_COUNTRY, demo=True)
    key = companies.scope_key(user_id, companies.DEMO)
    rows = validated_rows()
    for mod in ORDER:
        store.put_dataset(key, mod, rows[mod], source="demo", confirmed=True, extra={"currency": CURRENCY, "sample": True, "demoCompany": COMPANY_NAME})
    record_history(store, key, "demo", None, "Demo company loaded: 12 months, all ten modules (fictional sample data)")
    return {"company": entry, "modules": list(ORDER), "months": len(MONTHS)}
