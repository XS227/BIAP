"""SMB modules: data contract, templates, importer (CSV/Excel/manual/PDF text), ratios and calculators. Synthetic data only."""
import io
import math
from pathlib import Path

import pytest

from global_markets.smb import fields, importer, modules, ratios, templates
from global_markets.smb.fields import MODULES, ORDER

ROOT = Path(__file__).resolve().parents[2]


# ---- contract and generated documents
def test_ten_modules_with_english_names_and_persian_equivalents():      # 0.3.36: nine -> ten (Cash Flow added)
    assert set(ORDER) == {"kpi", "risk", "pricing", "unit_economics", "campaign", "governance", "journey", "voc", "behavior", "cashflow"}
    for m in MODULES.values():
        assert m.fa and m.purpose_fa
        for c in m.columns:
            assert c.name.isascii() and c.name == c.name.lower() and c.fa and not c.fa.isascii()
        for row in m.sample:
            assert len(row) == len(m.columns)


def test_generated_guide_and_templates_in_the_repository_match_the_contract():
    assert (ROOT / "docs" / "SMB_DATA_GUIDE.md").read_text(encoding="utf-8") == templates.guide_markdown()
    for module in ORDER:
        assert (ROOT / "docs" / "smb" / "templates" / f"{module}.csv").read_text(encoding="utf-8") == templates.csv_template(module)


@pytest.mark.parametrize("module", ORDER)
def test_every_template_imports_cleanly_from_csv_and_excel(module):
    csv_res = importer.from_csv(module, templates.csv_template(module).encode())
    assert csv_res["ok"], csv_res["issues"]
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(templates.xlsx_template()))
    assert set(ORDER) <= set(wb.sheetnames) and "columns" in wb.sheetnames
    xl_res = importer.from_excel(module, templates.xlsx_template())
    assert xl_res["ok"], xl_res["issues"]
    assert xl_res["rows"] == csv_res["rows"]
    assert modules.compute(module, csv_res["rows"]).get("available", True) is not False


# ---- numbers and periods
@pytest.mark.parametrize("text,value", [("1 234,50", 1234.5), ("1.234,50", 1234.5), ("1,234.50", 1234.5), ("(120)", -120.0), ("\u22125", -5.0), ("12 345", 12345.0),
                                         ("0,5", 0.5), ("kr 5 000", 5000.0), ("۱۲۳", 123.0), ("1.234.567", 1234567.0), ("3.8", 3.8), ("12,50 kr", 12.5)])
def test_numbers_in_nordic_and_english_notation(text, value):
    assert importer.parse_number(text) == value


@pytest.mark.parametrize("text", ["1,234", "1.234", "abc", "1,2,3", "12-3"])
def test_ambiguous_or_invalid_numbers_are_refused_not_guessed(text):
    with pytest.raises(ValueError):
        importer.parse_number(text)


def test_periods():
    assert importer.parse_period("2026-1") == "2026-01" and importer.parse_period("2025") == "2025"
    for bad in ("26-01", "2026-13", "jan 2026"):
        with pytest.raises(ValueError):
            importer.parse_period(bad)


# ---- importer behaviour
def test_semicolon_csv_cp1252_and_nordic_headers():
    text = "Periode;Omsetning;Kostnader;Kunder\n2026-01;180 000,50;132000;420\n2026-02;186500;136000;431\n"
    res = importer.from_csv("kpi", text.encode("cp1252"))
    assert res["ok"] and res["rows"][0] == {"period": "2026-01", "revenue": 180000.5, "costs": 132000.0, "customers": 420}


def test_issues_are_row_precise_and_nothing_is_guessed():
    res = importer.from_csv("kpi", b"period,revenue,costs\n2026-01,abc,5\n,100,5\n2026-03,100,\n")
    assert not res["ok"]
    codes = {(i["row"], i["column"], i["code"]) for i in res["issues"]}
    assert (1, "revenue", "invalid_value") in codes and (2, "period", "required_empty") in codes
    assert res["rows"][2]["costs"] is None


def test_missing_required_column_and_any_of_group():
    assert importer.from_csv("kpi", b"period,costs\n2026-01,5\n")["missingColumns"] == ["revenue"]
    assert importer.from_csv("campaign", b"channel,spend\nads,10\n")["missingColumns"] == ["conversions or revenue"]
    assert importer.from_csv("campaign", b"channel,spend,revenue\nads,10,50\n")["ok"]


def test_manual_records_and_unknown_columns_reported():
    res = importer.from_records("journey", [{"stage": "a", "users": "100"}, {"stage": "b", "users": "40", "extra": "x"}])
    assert res["ok"] and res["unknownColumns"] == ["extra"] and res["rows"][1]["users"] == 40
    assert not importer.from_records("journey", [{"stage": "a", "users": "10.5"}])["ok"]          # whole persons only


def test_currency_must_be_a_supported_one():
    rows = templates.csv_template("risk").replace("NOK", "XXX").encode()
    assert any(i["column"] == "currency" for i in importer.from_csv("risk", rows)["issues"])


def test_limits_and_hostile_files():
    with pytest.raises(importer.ImportRejected):
        importer.read_csv(b"")
    with pytest.raises(importer.ImportRejected):
        importer.read_csv(b"a,b\n" + b"x" * (importer.MAX_BYTES + 1))
    with pytest.raises(importer.ImportRejected):
        importer.read_excel(b"not a zip")
    with pytest.raises(importer.ImportRejected):
        importer.read_csv(("a," * 70 + "\n1\n").encode())


def test_excel_formulas_are_not_evaluated():
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["period", "revenue"])
    ws.append(["2026-01", "=1+1"])
    buf = io.BytesIO()
    wb.save(buf)
    res = importer.from_excel("kpi", buf.getvalue())
    assert not res["ok"] and res["issues"][0]["column"] == "revenue"              # no cached value: refused, never computed


# ---- PDF (text rules, no LLM)
STATEMENT = """Årsregnskap 2025 (tall i NOK)
Sum eiendeler 2 100 000 1 980 000
Sum omløpsmidler 950 000 880 000
Sum kortsiktig gjeld 620 000 600 000
Sum egenkapital 850 000 770 000
Sum gjeld 1 250 000 1 210 000
Opptjent egenkapital 410 000 330 000
Driftsresultat 260 000 210 000
Rentekostnader 38 000 41 000
"""


def test_statement_text_is_proposed_with_its_source_line():
    res = importer.extract_statement_text(STATEMENT)
    f = res["fields"]
    assert res["currency"] == "NOK" and res["scale"] == 1.0
    assert f["total_assets"]["value"] == 2100000 and "Sum eiendeler" in f["total_assets"]["line"]
    assert f["current_assets"]["value"] == 950000 and f["total_equity"]["value"] == 850000 and f["operating_income"]["value"] == 260000


def test_single_space_columns_are_flagged_ambiguous():
    f = importer.extract_statement_text("Sum eiendeler 950 000 880 000\n")["fields"]["total_assets"]
    assert f["value"] == 950000 and f["ambiguous"] is True
    assert "ambiguous" not in importer.extract_statement_text("Sum eiendeler  950 000   880 000\n")["fields"]["total_assets"]


def test_scale_in_thousands_is_applied_and_visible():
    res = importer.extract_statement_text("Beløp i TNOK\nSum eiendeler 2 100\n")
    assert res["scale"] == 1000 and res["fields"]["total_assets"]["value"] == 2100000


def test_pdf_extraction_requires_confirmation_and_names_what_is_missing():
    pdf = _pdf(STATEMENT)
    out = importer.extract_pdf(pdf)
    assert out["confirmationRequired"] is True and out["method"] == "text-layer"
    assert out["stillMissing"] == ["total_liabilities"] or "current_liabilities" not in out["stillMissing"]
    assert "total_assets" in out["fields"]
    with pytest.raises(importer.ImportRejected):
        importer.extract_pdf(b"hello")


def _pdf(text: str) -> bytes:
    """A minimal one-page PDF with a text layer, built by hand (no extra dependency)."""
    lines = text.splitlines()
    stream = "BT /F1 10 Tf 12 TL 40 780 Td " + " ".join(f"({ln.replace('(', '[').replace(')', ']').encode('latin-1', 'replace').decode('latin-1')}) Tj T*" for ln in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body.encode("latin-1") + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()


# ---- Altman Z'' and ratios
ROW = {"period": "2025", "currency": "NOK", "current_assets": 950000, "current_liabilities": 620000, "retained_earnings": 410000, "operating_income": 260000,
       "total_assets": 2100000, "total_liabilities": 1250000, "total_equity": 850000, "revenue": 3400000, "gross_profit": 1500000, "net_income": 190000,
       "interest_expense": 38000, "cash": 260000, "inventory": 180000, "debt_service": 140000}


def test_altman_hand_calculation():
    z = 6.56 * (950000 - 620000) / 2100000 + 3.26 * 410000 / 2100000 + 6.72 * 260000 / 2100000 + 1.05 * 850000 / 1250000
    a = ratios.altman_private(ROW)
    assert a["available"] and a["value"] == pytest.approx(z, abs=1e-4) and a["zone"] == "safe"
    assert set(a["components"]) == {"working_capital_to_assets", "retained_earnings_to_assets", "ebit_to_assets", "equity_to_liabilities"}


def test_private_altman_equals_the_existing_risk_agent_function():
    from global_markets import risk_agent
    from global_markets.models import GlobalCompany
    company = GlobalCompany(country="NO", exchange="PRIVATE", currency="NOK", ticker="X", name="X", current_assets=950000.0, current_liabilities=620000.0,
                            retained_earnings=410000.0, operating_income=260000.0, total_assets=2100000.0, total_equity=850000.0, total_liabilities=1250000.0)
    ref = risk_agent.altman_signal(company)
    assert ref["value"] == pytest.approx(ratios.altman_private(ROW)["value"], abs=1e-3)


@pytest.mark.parametrize("z_inputs,zone", [(dict(retained_earnings=-900000, operating_income=-300000, total_equity=-100000), "distress"),
                                            (dict(retained_earnings=0, operating_income=60000, total_equity=850000, current_assets=700000), "grey")])
def test_zones(z_inputs, zone):
    assert ratios.altman_private({**ROW, **z_inputs})["zone"] == zone


def test_missing_input_switches_off_only_what_needs_it_and_names_it():
    row = {k: v for k, v in ROW.items() if k not in ("retained_earnings", "inventory", "interest_expense")}
    a = ratios.altman_private(row)
    assert not a["available"] and a["missing"] == ["retained_earnings"] and a["value"] is None
    by = {m["id"]: m for m in ratios.ratios(row)}
    assert by["quick_ratio"]["value"] is None and by["quick_ratio"]["missing"] == ["inventory"]
    assert by["interest_coverage"]["missing"] == ["interest_expense"]
    assert by["current_ratio"]["value"] == pytest.approx(950000 / 620000, abs=1e-4)


def test_ratio_values_and_zero_and_negative_equity_guards():
    by = {m["id"]: m for m in ratios.ratios(ROW)}
    assert by["quick_ratio"]["value"] == pytest.approx((950000 - 180000) / 620000, abs=1e-4)
    assert by["operating_margin"]["value"] == pytest.approx(260000 / 3400000, abs=1e-4)
    assert by["interest_coverage"]["value"] == pytest.approx(260000 / 38000, abs=1e-3)
    assert by["debt_to_equity"]["value"] == pytest.approx(1250000 / 850000, abs=1e-4)
    neg = {m["id"]: m for m in ratios.ratios({**ROW, "total_equity": -5000, "interest_expense": 0})}
    assert neg["debt_to_equity"]["value"] is None and "negative" in neg["debt_to_equity"]["note"]
    assert neg["interest_coverage"]["value"] is None and neg["interest_coverage"]["reason"].endswith("is zero")


def test_assessment_orders_years_and_reports_trend():
    out = ratios.assess([{**ROW, "period": "2024", "operating_income": 100000}, ROW])
    assert [y["period"] for y in out["years"]] == ["2025", "2024"]
    assert out["trend"]["to"] == "2025" and out["trend"]["zChange"] > 0


# ---- other calculators
def test_kpi_growth_margin_and_target():
    rows = [{"period": "2026-01", "revenue": 100.0, "costs": 60.0, "customers": 10, "target_revenue": 120.0}, {"period": "2026-02", "revenue": 120.0, "costs": 66.0, "customers": 12, "target_revenue": 120.0}]
    p = modules.kpi(rows)["periods"]
    assert p[0]["growthPct"] is None and p[1]["growthPct"] == 20.0 and p[1]["marginPct"] == 45.0 and abs(p[0]["targetAttainmentPct"] - 83.33) < 0.005


def test_pricing_margin_and_elasticity_needs_variation():
    few = [{"product": "a", "price": 10.0, "quantity": 5.0, "unit_cost": 4.0}, {"product": "a", "price": 12.0, "quantity": 4.0, "unit_cost": 4.0}]
    assert modules.pricing(few)["products"][0]["elasticity"] is None
    many = [{"product": "a", "price": p, "quantity": 1000 * p ** -2, "unit_cost": 1.0} for p in (5.0, 6.0, 7.0, 8.0, 9.0, 10.0)]
    item = modules.pricing(many)["products"][0]
    assert item["elasticity"] == pytest.approx(-2.0, abs=1e-6) and item["elasticityR2"] == pytest.approx(1.0, abs=1e-6)


def test_unit_economics():
    rows = [{"period": "2026-01", "marketing_spend": 1000.0, "new_customers": 10, "revenue": 5000.0, "active_customers": 100, "churned_customers": 5, "variable_cost": 2000.0},
            {"period": "2026-02", "marketing_spend": 1000.0, "new_customers": 10, "revenue": 5000.0, "active_customers": 100, "churned_customers": 5, "variable_cost": 2000.0}]
    m = {x["id"]: x["value"] for x in modules.unit_economics(rows)["metrics"]}
    assert m["cac"] == 100 and m["arpu"] == 50 and m["churn_rate"] == 0.05 and m["contribution_margin"] == 0.6 and m["ltv"] == 600 and m["ltv_to_cac"] == 6
    nochurn = modules.unit_economics([{**r, "churned_customers": 0} for r in rows])
    assert {x["id"]: x["value"] for x in nochurn["metrics"]}["ltv"] is None and nochurn["notes"]


def test_campaign_governance_journey_voc_behavior():
    c = modules.campaign([{"channel": "a", "spend": 100.0, "clicks": 50, "impressions": 5000, "conversions": 5, "revenue": 400.0}])["channels"][0]
    assert c["cpc"] == 2 and c["cpa"] == 20 and c["roas"] == 4 and c["ctrPct"] == 1.0
    g = modules.governance([{"kpi_name": "k", "owner": "x", "target": 5.0, "current_value": 7.5, "direction": "lower_better"}, {"kpi_name": "m", "owner": None, "target": 1.0}])
    assert [i["status"] for i in g["items"]] == ["off_track", "no_value"]      # a missing owner no longer blocks the status
    j = modules.journey([{"stage": "a", "users": 100}, {"stage": "b", "users": 40}, {"stage": "c", "users": 30}])
    assert j["stages"][1]["stepConversionPct"] == 40.0 and j["largestDropOff"] == "b"
    v = modules.voc([{"theme": "t", "score": 4.0, "responses": 10}, {"theme": "t", "score": 2.0, "responses": 30}, {"theme": "u", "score": 5.0}])
    assert v["lowestTheme"] == "t" and v["themes"][0]["averageScore"] == 2.5
    b = modules.behavior([{"cohort": "x", "period_offset": 0, "active_users": 100}, {"cohort": "x", "period_offset": 1, "active_users": 60}])
    assert b["cohorts"][0]["retentionPct"] == {"0": 100.0, "1": 60.0}


def test_too_few_rows_is_reported_not_computed():
    assert modules.compute("journey", [{"stage": "a", "users": 1}]) == {"module": "journey", "available": False, "reason": "needs_more_rows", "have": 1, "need": 2}


def test_no_llm_or_network_in_the_package():
    src = "".join(p.read_text() for p in (Path(modules.__file__).parent).glob("*.py"))
    for needle in ("anthropic", "openai", "requests", "urllib", "httpx", "socket"):
        assert needle not in src.lower(), needle
