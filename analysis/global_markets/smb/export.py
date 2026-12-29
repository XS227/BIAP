"""Excel export of the customer's SAVED, confirmed datasets: Summary, one data sheet and one readable results sheet per module, native Excel charts.

Pure function of what is passed in (no network, no store access). Text that starts like a formula is written as text so a customer's own cell values
can never run as a formula in the exported file.
"""
from __future__ import annotations

import io
from typing import Optional

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference, Series
from openpyxl.styles import Alignment, Font, PatternFill

from . import NOTICE_EN, modules
from .fields import MODULES, ORDER

_HEAD = Font(bold=True, color="FFFFFF")
_FILL = PatternFill("solid", fgColor="1F4E79")
_RISKY = ("=", "+", "-", "@", "\t", "\r")


def _put(ws, row: list) -> None:
    ws.append(row)
    for cell in ws[ws.max_row]:
        if isinstance(cell.value, str) and cell.value.startswith(_RISKY):
            cell.data_type = "s"


def _header(ws, row: int, width: int) -> None:
    for c in ws[row][:width]:
        c.font, c.fill, c.alignment = _HEAD, _FILL, Alignment(wrap_text=True, vertical="center")


def _widths(ws) -> None:
    for col in ws.columns:
        longest = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[col[0].column_letter].width = min(max(10, longest + 2), 48)


def _table(ws, headers: list, rows: list[list], formats: Optional[dict] = None) -> int:
    """Writes a header row and the rows at the bottom of the sheet; returns the header row number."""
    if ws.max_row > 1 or ws["A1"].value is not None:
        ws.append([])
    _put(ws, headers)
    top = ws.max_row
    _header(ws, top, len(headers))
    for r in rows:
        _put(ws, r)
    for idx, fmt in (formats or {}).items():
        for r in range(top + 1, ws.max_row + 1):
            ws.cell(row=r, column=idx).number_format = fmt
    return top


def _chart(kind: str, title: str, ws, top: int, n: int, cols: list, anchor: str, y_title: str = "", line_cols: Optional[list] = None):
    """Native chart over table rows top+1..top+n (header row ``top``, categories in column A). ``line_cols`` are drawn as lines over the bars."""
    ch = BarChart() if kind == "bar" else LineChart()
    ch.title, ch.height, ch.width = title, 8, 16
    if y_title:
        ch.y_axis.title = y_title
    ch.x_axis.delete = ch.y_axis.delete = False
    cats = Reference(ws, min_col=1, min_row=top + 1, max_row=top + n)
    for c in cols:
        ch.add_data(Reference(ws, min_col=c, min_row=top, max_row=top + n), titles_from_data=True)
    ch.set_categories(cats)
    if line_cols:
        ln = LineChart()
        for c in line_cols:
            ln.add_data(Reference(ws, min_col=c, min_row=top, max_row=top + n), titles_from_data=True)
        ln.set_categories(cats)
        ch += ln
    ws.add_chart(ch, anchor)
    return ch


def _below(ws, n_charts_rows: int = 2) -> str:
    return f"A{ws.max_row + n_charts_rows}"


# ---------------------------------------------------------------- results per module
def _res_kpi(ws, result: dict, rows: list) -> None:
    by = {r["period"]: r for r in rows}
    data = [[p["period"], p["revenue"], (by.get(p["period"]) or {}).get("costs"), p["growthPct"], p["marginPct"], p["revenuePerCustomer"], p["targetAttainmentPct"]] for p in result["periods"]]
    top = _table(ws, ["Period", "Revenue", "Costs", "Revenue growth (%)", "Profit margin (%)", "Revenue per customer", "Target attainment (%)"], data,
                 {2: "#,##0", 3: "#,##0", 4: "0.0", 5: "0.0", 6: "#,##0", 7: "0.0"})
    _chart("bar", "Revenue and costs", ws, top, len(data), [2], _below(ws), y_title="Amount", line_cols=[3])
    _chart("line", "Revenue growth and profit margin (%)", ws, top, len(data), [4, 5], f"K{top}")


def _res_risk(ws, result: dict, rows: list) -> None:
    by = {str(r["period"]): r for r in rows}
    years = sorted(result["years"], key=lambda y: str(y["period"]))
    data = [[y["period"], y["altman"]["value"], y["altman"].get("zone") or "n/a", (by.get(str(y["period"])) or {}).get("revenue"), (by.get(str(y["period"])) or {}).get("net_income")] for y in years]
    top = _table(ws, ["Year", "Altman Z'' score", "Zone (safe above 2.6, distress below 1.1)", "Revenue", "Net income"], data, {2: "0.00", 4: "#,##0", 5: "#,##0"})
    n = len(data)
    _chart("bar", "Altman Z'' by year", ws, top, n, [2], _below(ws), y_title="Z''")
    _chart("bar", "Revenue and net income", ws, top, n, [4, 5], f"K{top}")
    labels: dict = {}
    for y in years:
        for m in y["ratios"]:
            labels.setdefault(m["id"], (m["name"]["en"], m["unit"]))
    ws.append([])
    ws.append(["Financial ratios (empty = not enough figures entered)"])
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    ratio_rows = []
    for mid, (name, unit) in labels.items():
        vals = []
        for y in years:
            m = next((x for x in y["ratios"] if x["id"] == mid), None)
            v = m["value"] if m and m["available"] else None
            vals.append(None if v is None else (v * 100 if unit == "ratio" else v))
        ratio_rows.append([name, "%" if unit == "ratio" else "times (x)"] + vals)
    _table(ws, ["Ratio", "Unit"] + [str(y["period"]) for y in years], ratio_rows, {i: "0.00" for i in range(3, 3 + len(years))})


def _res_campaign(ws, result: dict, rows: list) -> None:
    rev: dict = {}
    for r in rows:
        if r.get("revenue") is not None:
            rev[r["channel"]] = rev.get(r["channel"], 0) + r["revenue"]
    data = [[c["channel"], c["spend"], rev.get(c["channel"]), c["ctrPct"], c["cpc"], c["cpa"], c["roas"]] for c in result["channels"]]
    top = _table(ws, ["Channel", "Spend", "Revenue", "Click-through rate (%)", "Cost per click", "Cost per acquisition", "Return on ad spend (x)"], data,
                 {2: "#,##0", 3: "#,##0", 4: "0.00", 5: "0.00", 6: "0.00", 7: "0.00"})
    _chart("bar", "Spend vs revenue by channel", ws, top, len(data), [2, 3], _below(ws))


def _res_journey(ws, result: dict, rows: list) -> None:
    data = [[s["stage"], s["users"], s["stepConversionPct"], s["dropOffPct"], s["fromFirstPct"]] for s in result["stages"]]
    top = _table(ws, ["Stage", "People", "Step conversion (%)", "Drop-off (%)", "Share of first stage (%)"], data, {2: "#,##0", 3: "0.0", 4: "0.0", 5: "0.0"})
    _chart("bar", "Customer journey funnel", ws, top, len(data), [2], _below(ws))
    if result.get("largestDropOff"):
        ws.append([])
        _put(ws, ["Largest drop-off at stage:", result["largestDropOff"]])


def _res_behavior(ws, result: dict, rows: list) -> None:
    offsets = sorted({int(k) for c in result["cohorts"] if c["retentionPct"] for k in c["retentionPct"]})
    data = [[c["cohort"], c["size"]] + [(c["retentionPct"] or {}).get(str(o)) for o in offsets] for c in result["cohorts"]]
    top = _table(ws, ["Cohort", "Cohort size"] + [f"Period {o} retention (%)" for o in offsets], data, {i: "0.0" for i in range(3, 3 + len(offsets))})
    if offsets and data:
        ch = LineChart()
        ch.title, ch.height, ch.width = "Cohort retention (%)", 8, 16
        ch.x_axis.delete = ch.y_axis.delete = False
        ch.y_axis.title = "% still active"
        for i in range(len(data)):
            ch.series.append(Series(Reference(ws, min_col=3, max_col=2 + len(offsets), min_row=top + 1 + i), title=str(data[i][0])))
        ch.set_categories(Reference(ws, min_col=3, max_col=2 + len(offsets), min_row=top))
        ws.add_chart(ch, _below(ws))


def _res_voc(ws, result: dict, rows: list) -> None:
    data = [[t["theme"], t["averageScore"], t["scaleMax"], t["scorePct"], t["responses"]] for t in result["themes"]]
    top = _table(ws, ["Theme", "Average score", "Top of scale", "Score (% of scale)", "Responses"], data, {2: "0.00", 4: "0.0", 5: "#,##0"})
    _chart("bar", "Score by theme (% of scale)", ws, top, len(data), [4], _below(ws))


def _res_pricing(ws, result: dict, rows: list) -> None:
    data = [[p["product"], p["observations"], p["unitsSold"], p["revenue"], p["averagePrice"], p["averageUnitCost"], p["unitMargin"], p["marginPct"], p["priceVsCompetitorPct"], p["elasticity"]]
            for p in result["products"]]
    top = _table(ws, ["Product", "Observations", "Units sold", "Revenue", "Average price", "Average unit cost", "Unit margin", "Margin (%)", "Price vs competitor (%)", "Price elasticity"],
                 data, {4: "#,##0", 5: "#,##0.00", 6: "#,##0.00", 7: "#,##0.00", 8: "0.0", 9: "0.0", 10: "0.00"})
    if any(p["unitMargin"] is not None for p in result["products"]):
        _chart("bar", "Unit margin by product", ws, top, len(data), [7], _below(ws))
    for n in sorted({p["elasticityNote"] for p in result["products"] if p.get("elasticityNote")}):
        _put(ws, [n])


_UE_UNITS = {"cac": "currency", "arpu": "currency", "churn_rate": "% per period", "contribution_margin": "%", "ltv": "currency", "ltv_to_cac": "times (x)", "payback_periods": "periods"}


def _res_unit_economics(ws, result: dict, rows: list) -> None:
    data = []
    for m in result["metrics"]:
        unit, v = _UE_UNITS.get(m["id"], m.get("unit") or ""), m["value"]
        data.append([m["name"]["en"], None if v is None else (v * 100 if unit.startswith("%") else v), unit])
    _table(ws, ["Metric", "Value", "Unit"], data, {2: "#,##0.00"})
    money = [i for i, m in enumerate(result["metrics"]) if m["id"] in ("cac", "arpu", "ltv") and m["value"] is not None]
    if len(money) >= 2:
        ws.append([])
        ws.append(["Chart data (currency metrics)"])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
        t2 = _table(ws, ["Metric", "Value"], [[data[i][0], data[i][1]] for i in money], {2: "#,##0.00"})
        _chart("bar", "CAC, revenue per customer and lifetime value", ws, t2, len(money), [2], _below(ws))
    for n in result.get("notes") or []:
        _put(ws, [n])


def _res_governance(ws, result: dict, rows: list) -> None:
    data = [[i["kpi"], i["owner"], i["target"], i["current"], i["unit"], i["cadence"], i["status"].replace("_", " ")] for i in result["items"]]
    _table(ws, ["KPI", "Owner", "Target", "Current value", "Unit", "Review cadence", "Status"], data, {3: "0.##", 4: "0.##"})
    counts = [[k.replace("_", " "), v] for k, v in sorted(result["counts"].items())]
    top = _table(ws, ["Status", "Number of KPIs"], counts)
    _chart("bar", "KPIs by status", ws, top, len(counts), [2], _below(ws))


_RESULTS = {"kpi": _res_kpi, "risk": _res_risk, "campaign": _res_campaign, "journey": _res_journey, "behavior": _res_behavior, "voc": _res_voc,
            "pricing": _res_pricing, "unit_economics": _res_unit_economics, "governance": _res_governance}


def _unavailable(result: dict) -> str:
    if result.get("reason") == "needs_more_rows":
        return f"Not enough rows to calculate: {result.get('have')} saved, at least {result.get('need')} needed."
    return "This module could not be calculated from the saved rows."


def included_modules(datasets: dict) -> list:
    return [m for m in ORDER if m in datasets and datasets[m].get("confirmed") and datasets[m].get("rows")]


def _advisor_sheets(wb, adv: dict) -> None:
    """Advisor sheets placed first: summary, findings, plan, metrics (calculated vs estimated), data quality and forecast (with a native chart)."""
    ws = wb.create_sheet("Advisor summary", 0)
    _put(ws, ["BIAP Business Advisor"]); ws["A1"].font = Font(bold=True, size=14)
    _put(ws, [adv["notice"]])
    if adv.get("sample"):
        _put(ws, ["SAMPLE DATA: fictional example figures, not this company's data."])
    _put(ws, ["Modules used", ", ".join(MODULES[m].en for m in adv["modulesUsed"])])
    _put(ws, ["Overall data coverage", f"{adv['overall']['modules']} of 9 modules ({adv['overall']['level']})"])
    _put(ws, ["Findings", ", ".join(f"{k}: {v}" for k, v in adv["counts"].items())])
    for w in adv.get("withheld", []):
        _put(ws, ["Withheld: " + w["what"], w["why"]])
    for m in adv.get("modulesMissing", []):
        _put(ws, ["Data gap: " + MODULES[m["module"]].en, "adds " + m["adds"]])
    _widths(ws); ws.column_dimensions["A"].width = 44; ws.column_dimensions["B"].width = 90
    fs = wb.create_sheet("Advisor findings", 1)
    _table(fs, ["Priority", "Severity", "Kind", "Finding", "Detail", "Basis", "Modules", "Rule used"],
           [[i + 1, f["severity"], f["kind"], f["title"], f["detail"], f["basis"], ", ".join(f["modules"]), f.get("rule", "")] for i, f in enumerate(adv["findings"])])
    _widths(fs)
    ps = wb.create_sheet("Advisor plan", 2)
    _table(ps, ["Horizon", "Priority", "Action", "Because", "Basis"], [["short term" if r["horizon"] == "short" else "long term", r["priority"], r["action"], r["because"], r["basis"]] for r in adv["recommendations"]])
    _widths(ps)
    ms = wb.create_sheet("Advisor metrics", 3)
    _table(ms, ["Module", "Metric", "Value", "Unit", "Calculated or estimated", "Data adequacy (periods)", "Assumptions"],
           [[MODULES[m["module"]].en, m["name"], m["value"], m["unit"], m["basis"], (f"{m['adequacy']['level']} ({m['adequacy']['periods']})" if m.get("adequacy") else ""), "; ".join(m.get("assumptions", []))] for m in adv["metrics"]])
    _widths(ms)
    qs = wb.create_sheet("Advisor data quality", 4)
    _table(qs, ["Module", "Rows", "Periods", "Completeness (%)", "Source", "Limitations"], [[MODULES[q["module"]].en, q["rows"], ", ".join(q["periods"]), q["completenessPct"], q["source"], "; ".join(q["limitations"])] for q in adv["dataQuality"]])
    _widths(qs)
    fc = adv.get("forecast") or {}
    fs2 = wb.create_sheet("Advisor forecast", 5)
    if not fc.get("available"):
        _put(fs2, ["Forecast withheld: " + str(fc.get("reason"))])
    else:
        hist = [[h["period"], h["revenue"], None, None, None] for h in fc["history"]]
        proj = [[x["period"], None, x["value"], x["low"], x["high"]] for x in fc["revenue"]["points"]]
        top = _table(fs2, ["Period", "Revenue (calculated)", "Forecast (estimate)", "Low (past variation)", "High (past variation)"], hist + proj, {2: "#,##0", 3: "#,##0", 4: "#,##0", 5: "#,##0"})
        _chart("line", "Monthly revenue: history and straight-line forecast", fs2, top, len(hist) + len(proj), [2, 3, 4, 5], _below(fs2))
        for lim in fc["limits"]:
            _put(fs2, [lim])
        _put(fs2, [f"Data adequacy: {fc['adequacy']['level']} ({fc['months']} months). Range = typical deviation of past months around the line, not a confidence level."])
    _widths(fs2)
    fs3 = wb.create_sheet("Advisor findings chart", 6)
    top = _table(fs3, ["Severity", "Number of findings"], [[k, v] for k, v in adv["counts"].items()])
    _chart("bar", "Findings by severity", fs3, top, 4, [2], _below(fs3))


def build_workbook(datasets: dict, advisor: Optional[dict] = None) -> bytes:
    """``datasets``: {module: {rows, source, savedAt, confirmed}}. Only confirmed datasets are included."""
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary.append(["Module", "Rows", "Source", "Saved", "Notice"])
    _header(summary, 1, 5)
    inc = included_modules(datasets)
    for m in inc:
        d = datasets[m]
        _put(summary, [MODULES[m].en, len(d["rows"]), d.get("source"), str(d.get("savedAt") or "")[:19].replace("T", " "), NOTICE_EN])
    summary.append([])
    _put(summary, ["Generated from the figures you saved in My Company. " + NOTICE_EN])
    if any(datasets[m].get("source") == "demo" for m in inc):
        _put(summary, ["SAMPLE DATA: modules with source 'demo' contain fictional example figures, not this company's data."])
    _widths(summary)
    for m in inc:
        d, cols = datasets[m], [c.name for c in MODULES[m].columns]
        ws = wb.create_sheet(f"{m} data"[:31])
        _put(ws, cols)
        _header(ws, 1, len(cols))
        for r in d["rows"]:
            _put(ws, [r.get(c) for c in cols])
        _widths(ws)
        ws.freeze_panes = "A2"
        rs = wb.create_sheet(f"{m} results"[:31])
        _put(rs, [MODULES[m].en + " - results"])
        rs["A1"].font = Font(bold=True, size=13)
        result = modules.compute(m, d["rows"])
        if result.get("available") is False:
            _put(rs, [_unavailable(result)])
        else:
            _RESULTS[m](rs, result, d["rows"])
        rs.append([])
        _put(rs, [NOTICE_EN])
        _widths(rs)
        rs.column_dimensions["A"].width = 34
    if advisor and advisor.get("available"):
        _advisor_sheets(wb, advisor)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
