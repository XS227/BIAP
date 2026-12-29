"""Excel export of the customer's SAVED, confirmed datasets: Summary, one data sheet and one readable results sheet per module, native Excel charts.

Pure function of what is passed in (no network, no store access). Text that starts like a formula is written as text so a customer's own cell values
can never run as a formula in the exported file.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Optional

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference, Series
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill

from . import NOTICE_EN, dashboard as _dash, insights as _ins, modules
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
    n = len(data)
    ws.conditional_formatting.add(f"D{top + 1}:E{top + n}", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C00000", bold=True)))      # negative growth or margin
    ws.conditional_formatting.add(f"D{top + 1}:D{top + n}", CellIsRule(operator="greaterThan", formula=["0"], font=Font(color="2E7D32")))              # revenue growth up is better
    ws.conditional_formatting.add(f"G{top + 1}:G{top + n}", CellIsRule(operator="lessThan", formula=["90"], fill=PatternFill("solid", bgColor="FFE699")))   # below 90% of target
    _chart("bar", "Revenue and costs", ws, top, len(data), [2], _below(ws), y_title="Amount", line_cols=[3])
    _chart("line", "Revenue growth and profit margin (%)", ws, top, len(data), [4, 5], f"K{top}")


def _res_risk(ws, result: dict, rows: list) -> None:
    by = {str(r["period"]): r for r in rows}
    years = sorted(result["years"], key=lambda y: str(y["period"]))
    data = [[y["period"], y["altman"]["value"], y["altman"].get("zone") or "n/a", (by.get(str(y["period"])) or {}).get("revenue"), (by.get(str(y["period"])) or {}).get("net_income")] for y in years]
    top = _table(ws, ["Year", "Altman Z'' score", "Zone (screening signal; safe above 2.6, distress below 1.1)", "Revenue", "Net income"], data, {2: "0.00", 4: "#,##0", 5: "#,##0"})
    n = len(data)
    _zone_colours(ws, f"C{top + 1}:C{top + n}")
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


def _advisor_sheets(wb, adv: dict, base: int = 0) -> None:
    """Advisor sheets placed first: summary, findings, plan, metrics (calculated vs estimated), data quality and forecast (with a native chart)."""
    ws = wb.create_sheet("Advisor summary", base)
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
    fs = wb.create_sheet("Advisor findings", base + 1)
    _table(fs, ["Priority", "Severity", "Kind", "Finding", "Detail", "Basis", "Modules", "Rule used"],
           [[i + 1, f["severity"], f["kind"], f["title"], f["detail"], f["basis"], ", ".join(f["modules"]), f.get("rule", "")] for i, f in enumerate(adv["findings"])])
    _widths(fs)
    ps = wb.create_sheet("Advisor plan", base + 2)
    _table(ps, ["Horizon", "Priority", "Action", "Because", "Basis"], [["short term" if r["horizon"] == "short" else "long term", r["priority"], r["action"], r["because"], r["basis"]] for r in adv["recommendations"]])
    _widths(ps)
    ms = wb.create_sheet("Advisor metrics", base + 3)
    _table(ms, ["Module", "Metric", "Value", "Unit", "Calculated or estimated", "Data adequacy (periods)", "Assumptions"],
           [[MODULES[m["module"]].en, m["name"], m["value"], m["unit"], m["basis"], (f"{m['adequacy']['level']} ({m['adequacy']['periods']})" if m.get("adequacy") else ""), "; ".join(m.get("assumptions", []))] for m in adv["metrics"]])
    _widths(ms)
    qs = wb.create_sheet("Advisor data quality", base + 4)
    _table(qs, ["Module", "Rows", "Periods", "Completeness (%)", "Source", "Limitations"], [[MODULES[q["module"]].en, q["rows"], ", ".join(q["periods"]), q["completenessPct"], q["source"], "; ".join(q["limitations"])] for q in adv["dataQuality"]])
    _widths(qs)
    fc = adv.get("forecast") or {}
    fs2 = wb.create_sheet("Advisor forecast", base + 5)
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
    fs3 = wb.create_sheet("Advisor findings chart", base + 6)
    top = _table(fs3, ["Severity", "Number of findings"], [[k, v] for k, v in adv["counts"].items()])
    _chart("bar", "Findings by severity", fs3, top, 4, [2], _below(fs3))


_GREEN, _RED, _AMBER, _GREY = "C6EFCE", "FFC7CE", "FFEB9C", "E7E6E6"
_SAMPLE_FILL = PatternFill("solid", fgColor="F4B183")
_SAMPLE_TEXT = "SAMPLE DATA: fictional example figures, not this company's data."
_UNIT_FMT = {"%": "0.0", "x": "0.00", "score": "0.00"}


def _fill(color: str, key: str = "bgColor") -> PatternFill:
    return PatternFill("solid", **{key: color, "fgColor" if key == "bgColor" else "bgColor": color})


def _zone_colours(ws, rng: str) -> None:
    """Zone colours are a screening signal only (safe is never a guarantee), so the cell text keeps the zone word."""
    for word, colour in (("safe", _GREEN), ("grey", _AMBER), ("distress", _RED)):
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{word}"'], fill=_fill(colour)))


def _cf_text(ws, rng: str, first: str, mapping: dict) -> None:
    """Colour a range by the text in column ``first`` of the same row (formula rule): {text: colour}."""
    for word, colour in mapping.items():
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'{first}="{word}"'], fill=_fill(colour)))


def _title(ws, text: str, sub: Optional[str] = None) -> None:
    _put(ws, [text])
    ws["A1"].font = Font(bold=True, size=14)
    if sub:
        _put(ws, [sub])


def _sample_banner(ws) -> None:
    _put(ws, [_SAMPLE_TEXT])
    for c in ws[ws.max_row]:
        c.fill, c.font = _SAMPLE_FILL, Font(bold=True)
    ws.sheet_properties.tabColor = "ED7D31"


def _fmt_value(unit: str, cur: Optional[str]) -> str:
    return _UNIT_FMT.get(unit, "#,##0")


def _executive_dashboard(ws, dash: dict, ins: dict, kpi_rows: list, risk_res: Optional[dict], company: Optional[str]) -> None:
    _title(ws, "BIAP My Company: Executive Dashboard", NOTICE_EN + " Rule based reading, no AI service.")
    if dash["sample"]:
        _sample_banner(ws)
    _put(ws, ["Company", company or "(not named)", "Currency", dash.get("currency") or "(not set)", "Generated (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d")])
    for c in ("A", "C", "E"):
        ws[f"{c}{ws.max_row}"].font = Font(bold=True)
    ws.append([])
    names = {"revenue": "Revenue", "costs": "Costs", "profit": "Revenue minus entered costs (profit)", "growthPct": "Revenue growth", "liquidity": "Liquidity (current ratio)", "health": "Financial health (Altman Z'')"}
    rows = []
    for k, label in names.items():
        t = dash["tiles"][k]
        ex = t.get("extra") or {}
        note = t["reason"] or ex.get("basis") or ex.get("note") or ""
        if k == "liquidity" and t["value"] is not None and ex.get("cashRatio") is not None:
            note = f"Cash ratio {ex['cashRatio']:.2f}"
        rows.append([label, t["value"] if t["value"] is not None else "not available", t["unit"] if t["unit"] != "currency" else (dash.get("currency") or "currency"), t["period"] or "", ex.get("zone", ""), note])
    top = _table(ws, ["Indicator", "Value", "Unit", "Period", "Zone (screening signal)", "Note"], rows)
    for i, k in enumerate(names):
        t = dash["tiles"][k]
        ws.cell(row=top + 1 + i, column=2).number_format = _fmt_value(t["unit"], None)
    _zone_colours(ws, f"E{top + 1}:E{top + len(rows)}")
    ws.conditional_formatting.add(f"B{top + 4}", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C00000", bold=True)))
    ws.conditional_formatting.add(f"B{top + 4}", CellIsRule(operator="greaterThan", formula=["0"], font=Font(color="2E7D32", bold=True)))
    ws.append([])
    _put(ws, ["Alerts (from the risk indicators of each module)"])
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    alerts = [[a["severity"], MODULES[a["module"]].en, a["text"]] for a in dash["alerts"]] or [["none", "", "No high or medium risk indicator from the saved figures."]]
    at = _table(ws, ["Severity", "Module", "Alert"], alerts)
    _cf_text(ws, f"A{at + 1}:C{at + len(alerts)}", f"$A{at + 1}", {"high": _RED, "medium": _AMBER, "low": _GREY})
    ws.append([])
    _put(ws, ["Management summary by module"])
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    srows = [[MODULES[m].en, "analysed" if i["available"] else "no data", i["executiveSummary"] if i["available"] else (i.get("reason") or "")] for m, i in ins.items()]
    _table(ws, ["Module", "Status", "Executive summary"], srows)
    for r in ws.iter_rows(min_row=ws.max_row - len(srows) + 1, max_row=ws.max_row):
        r[2].alignment = Alignment(wrap_text=True, vertical="top")
    if kpi_rows:
        ws.append([])
        _put(ws, ["Chart data: revenue and costs entered in KPI"])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
        ordered = sorted(kpi_rows, key=lambda r: r["period"])
        data = [[r["period"], r["revenue"], r.get("costs"), None if r.get("costs") is None else r["revenue"] - r["costs"]] for r in ordered]
        t2 = _table(ws, ["Period", "Revenue", "Costs", "Revenue minus entered costs"], data, {2: "#,##0", 3: "#,##0", 4: "#,##0"})
        _chart("bar", "Revenue and costs by period", ws, t2, len(data), [2, 3], "H4", y_title=dash.get("currency") or "Amount", line_cols=[4])
    if risk_res:
        ys = sorted(risk_res["years"], key=lambda y: str(y["period"]))
        ys = [y for y in ys if y["altman"]["available"]]
        if ys:
            ws.append([])
            _put(ws, ["Chart data: Altman Z'' (screening signal; safe above 2.6, distress below 1.1)"])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
            t3 = _table(ws, ["Year", "Altman Z''", "Safe above", "Distress below"], [[y["period"], y["altman"]["value"], ratios_safe(), ratios_dist()] for y in ys], {2: "0.00"})
            _chart("bar", "Altman Z'' by year with zone limits", ws, t3, len(ys), [2], "H22", y_title="Z''", line_cols=[3, 4])
    _put(ws, [])
    for col, w in zip("ABCDEF", (38, 22, 18, 16, 24, 70)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A4"


def ratios_safe() -> float:
    from .ratios import SAFE_ABOVE
    return SAFE_ABOVE


def ratios_dist() -> float:
    from .ratios import DISTRESS_BELOW
    return DISTRESS_BELOW


def _management_sheets(wb, ins: dict, sample: bool) -> None:
    ws = wb.create_sheet("Management summary")
    _title(ws, "Management summary", "Rule based reading of the saved figures; thresholds in the text are management rules of thumb. Basis: calculated = formula on entered figures; estimated = rests on assumptions.")
    if sample:
        _sample_banner(ws)
    rows = []
    for m, i in ins.items():
        name = MODULES[m].en
        if not i["available"]:
            rows.append([name, "Status", "", i.get("reason") or "not available", ""])
            for mi in i["missingInformation"]:
                rows.append([name, "Missing information", "", f"{mi['field']}: {mi['neededFor']}", ""])
            continue
        rows.append([name, "Executive summary", "", i["executiveSummary"], f"period {i['period']['label']}" if i.get("period") else ""])
        rows += [[name, "Key finding", "", f["text"], f["basis"]] for f in i["keyFindings"]]
        rows += [[name, "Positive indicator", "", p["text"], "; ".join(f"{e['metric']}={e['value']}" for e in p["evidence"])] for p in i["positive"]]
        rows += [[name, "Risk indicator", r["severity"], r["text"], "; ".join(f"{e['metric']}={e['value']}" for e in r["evidence"])] for r in i["risks"]]
        rows += [[name, f"Recommended action ({a['horizon']} term)", "", f"{a['priority']}. {a['text']}", ""] for a in i["actions"]]
        rows += [[name, "Missing information", "", f"{x['field']}: {x['neededFor']}", ""] for x in i["missingInformation"]]
        rows += [[name, "Improve analysis", "", f"Add {x['field']}: unlocks {x['unlocks']}", ""] for x in i["improve"]]
        rows += [[name, "Limit", "", x, ""] for x in i["limits"]]
    top = _table(ws, ["Module", "Section", "Severity", "Text", "Basis / evidence"], rows)
    for r in ws.iter_rows(min_row=top + 1, max_row=ws.max_row):
        r[3].alignment = Alignment(wrap_text=True, vertical="top")
    _cf_text(ws, f"C{top + 1}:C{ws.max_row}", f"$C{top + 1}", {"high": _RED, "medium": _AMBER, "low": _GREY})
    for col, w in zip("ABCDE", (28, 30, 10, 110, 40)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = f"A{top + 1}"
    ws.auto_filter.ref = f"A{top}:E{ws.max_row}"
    pc = wb.create_sheet("Period comparison")
    _title(pc, "Period comparison", "Direction follows the meaning of each figure: costs, churn, CAC and debt going up is worse; revenue, margin and retention going up is better.")
    if sample:
        _sample_banner(pc)
    prow = []
    for m, i in ins.items():
        c = i["periodComparison"]
        if not i["available"] or not c.get("available"):
            prow.append([MODULES[m].en, "(not available) " + (c.get("reason") or i.get("reason") or ""), "", "", None, None, None, None, "", ""])
            continue
        for r in c["rows"]:
            prow.append([MODULES[m].en, r["label"], c.get("previousLabel"), c.get("currentLabel"), r["previous"], r["current"], r["change"], r["changePct"], r["unit"], r["direction"]])
    pt = _table(pc, ["Module", "Metric", "Previous period", "Current period", "Previous value", "Current value", "Change (unit of metric)", "Change (%)", "Unit", "Direction"], prow,
                {5: "#,##0.00", 6: "#,##0.00", 7: "#,##0.00", 8: "0.0"})
    last = pc.max_row
    _cf_text(pc, f"G{pt + 1}:H{last}", f"$J{pt + 1}", {"better": _GREEN, "worse": _RED})
    _cf_text(pc, f"J{pt + 1}:J{last}", f"$J{pt + 1}", {"better": _GREEN, "worse": _RED, "neutral": _GREY, "unknown": _GREY})
    for col, w in zip("ABCDEFGHIJ", (28, 52, 16, 16, 16, 16, 18, 12, 14, 12)):
        pc.column_dimensions[col].width = w
    pc.freeze_panes = f"A{pt + 1}"


def _meta_line(i: Optional[dict], d: dict) -> str:
    src = d.get("source") or "unknown"
    per = (i or {}).get("period")
    cur = (i or {}).get("currency")
    return f"Source: {src}. Period: {per['label'] if per else 'not applicable'}. Currency: {cur or 'not set'}." + (" SAMPLE DATA: fictional example figures." if src == "demo" else "")


def build_workbook(datasets: dict, advisor: Optional[dict] = None, profile: Optional[dict] = None) -> bytes:
    """``datasets``: {module: {rows, source, savedAt, confirmed}}. Only confirmed datasets are included; sample (demo) data is left out when real data exists.

    Sheet order: Executive Dashboard, Management summary, Period comparison, advisor sheets (when given), Summary, then Data and Results per module.
    """
    used, sample = _ins.select(datasets)
    inc = [m for m in included_modules(datasets) if m in used]
    ins = {m: _ins.insight(m, used[m], profile) for m in inc}
    dash = _dash.build({m: used[m] for m in inc}, profile)
    wb = Workbook()
    ws0 = wb.active
    ws0.title = "Executive Dashboard"
    kpi_rows = used["kpi"]["rows"] if "kpi" in used else []
    risk_res = modules.compute("risk", used["risk"]["rows"]) if "risk" in used else None
    _executive_dashboard(ws0, dash, ins, kpi_rows, risk_res, (profile or {}).get("companyName"))
    _management_sheets(wb, ins, sample)
    summary = wb.create_sheet("Summary")
    summary.append(["Module", "Rows", "Source", "Saved", "Notice", "Period", "Currency"])
    _header(summary, 1, 7)
    for m in inc:
        d = used[m]
        i = ins[m]
        _put(summary, [MODULES[m].en, len(d["rows"]), d.get("source"), str(d.get("savedAt") or "")[:19].replace("T", " "), NOTICE_EN, (i.get("period") or {}).get("label", ""), i.get("currency") or ""])
    summary.append([])
    _put(summary, ["Generated from the figures you saved in My Company. " + NOTICE_EN])
    if sample:
        _put(summary, [_SAMPLE_TEXT + " Modules with source 'demo' contain fictional example figures."])
    summary.freeze_panes = "A2"
    _widths(summary)
    for m in inc:
        d, cols = used[m], [c.name for c in MODULES[m].columns]
        is_sample = d.get("source") == "demo"
        ws = wb.create_sheet(f"{m} data"[:31])
        _put(ws, cols)
        _header(ws, 1, len(cols))
        for c, cell in zip(MODULES[m].columns, ws[1]):
            cell.comment = Comment(f"{c.en} ({'required' if c.required else 'optional'}; {c.kind}" + (f"; amounts in {ins[m]['currency']}" if c.kind == "number" and ins[m].get("currency") else "") + ")", "BIAP")
        for r in d["rows"]:
            _put(ws, [r.get(c) for c in cols])
        for ci, c in enumerate(MODULES[m].columns, start=1):
            if c.kind in ("number", "int"):
                for row in range(2, ws.max_row + 1):
                    ws.cell(row=row, column=ci).number_format = "#,##0.##"
        _widths(ws)
        ws.freeze_panes = "A2"
        mc = len(cols) + 2                                                       # record of source, period and currency, beside the table
        ws.cell(row=1, column=mc, value="Record of this data: " + _meta_line(ins[m], d) + f" Saved: {str(d.get('savedAt') or '')[:19].replace('T', ' ')}.").font = Font(bold=True)
        ws.column_dimensions[ws.cell(row=1, column=mc).column_letter].width = 90
        if is_sample:
            ws.sheet_properties.tabColor = "ED7D31"
            ws.cell(row=2, column=mc, value=_SAMPLE_TEXT).fill = _SAMPLE_FILL        # data always has at least one row, so row 2 exists
        rs = wb.create_sheet(f"{m} results"[:31])
        _put(rs, [MODULES[m].en + " - results"])
        rs["A1"].font = Font(bold=True, size=13)
        result = modules.compute(m, d["rows"])
        if result.get("available") is False:
            _put(rs, [_unavailable(result)])
        else:
            _RESULTS[m](rs, result, d["rows"])
            if rs["A2"].value is None:
                rs["A2"] = _meta_line(ins[m], d) + (f" Amounts in {ins[m]['currency']}." if ins[m].get("currency") else "")
                rs["A2"].font = Font(italic=True)
        if is_sample:
            rs.sheet_properties.tabColor = "ED7D31"
        rs.append([])
        _put(rs, [NOTICE_EN])
        _widths(rs)
        rs.column_dimensions["A"].width = 34
    if advisor and advisor.get("available"):
        _advisor_sheets(wb, advisor, 3)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
