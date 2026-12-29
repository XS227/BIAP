"""SMB V2 financial intelligence. Expected numbers are HAND CALCULATIONS from the demo 2025 statement (Fjordbakeri AS), written out in each test."""
import copy
import json
import math
import os

import pytest
from fastapi.testclient import TestClient

from global_markets import decision_logic
from global_markets.smb import cashflow, demo_company as D, financial_intel as FI, store as st
from global_markets.smb.fields import MODULES

# 2025 statement (NOK): CA 950,000  CL 620,000  RE 410,000  EBIT 260,000  TA 2,100,000  TL 1,250,000  Equity 850,000  Revenue 3,400,000  GP 1,500,000
# NI 190,000  interest 38,000  cash 260,000  inventory 180,000  debt service 140,000  D&A 120,000  interest-bearing debt 700,000
ROW25 = {"period": "2025", "currency": "NOK", "current_assets": 950000, "current_liabilities": 620000, "retained_earnings": 410000, "operating_income": 260000,
         "total_assets": 2100000, "total_liabilities": 1250000, "total_equity": 850000, "revenue": 3400000, "gross_profit": 1500000, "net_income": 190000,
         "interest_expense": 38000, "cash": 260000, "inventory": 180000, "debt_service": 140000, "depreciation_amortization": 120000, "total_debt": 700000}
ROW24 = {**ROW25, "period": "2024", "net_income": 150000, "revenue": 3050000}


def ds(*rows, source="manual", origin=None):
    d = {"rows": list(rows), "confirmed": True, "source": source}
    if origin:
        d["origin"] = origin
    return d


def met(fi, mid):
    return next(m for g in fi["metrics"].values() for m in g if m["id"] == mid)


def test_ratio_groups_hand_calculation_with_formula_inputs_basis_period():
    fi = FI.compute({"risk": ds(ROW25, ROW24)}, {"companyType": "smb", "industry": "Retail"})
    expect = {"current_ratio": 950 / 620, "quick_ratio": (950 - 180) / 620, "cash_ratio": 260 / 620, "working_capital": 330000,
              "debt_to_equity": 1250 / 850, "interest_bearing_debt_to_equity": 700 / 850, "debt_to_assets": 1250 / 2100, "equity_ratio": 850 / 2100,
              "gross_margin": 1500 / 3400, "operating_margin": 260 / 3400, "net_margin": 190 / 3400, "ebitda": 380000, "ebitda_margin": 380 / 3400,
              "roa": 190 / 2100, "roe": 190 / 850, "asset_turnover": 3400 / 2100, "interest_coverage": 260 / 38, "debt_service_coverage": 380 / 140}
    for mid, v in expect.items():
        m = met(fi, mid)
        assert m["available"] and m["value"] == pytest.approx(v, abs=1e-4), mid
        assert m["formula"] and m["inputs"] and m["period"] == "2025" and m["basis"] == "calculated" and m["currency"] == "NOK" and m["origin"] == "internal", mid
    assert fi["period"] == "2025" and fi["previousPeriod"] == "2024" and fi["inputSource"] == "financial health dataset"
    nm = met(fi, "net_margin")                                                               # previous year: 150,000 / 3,050,000
    assert nm["previous"]["value"] == pytest.approx(150 / 3050, abs=1e-4) and nm["change"] == pytest.approx(190 / 3400 - 150 / 3050, abs=1e-4)


def test_missing_inputs_are_unavailable_with_a_reason_never_zero_and_ebit_proxy_is_estimated():
    row = {k: v for k, v in ROW25.items() if k not in ("depreciation_amortization", "total_debt", "cash", "interest_expense", "net_income")}
    fi = FI.compute({"risk": ds(row)}, {})
    for mid, miss in (("cash_ratio", "cash"), ("interest_coverage", "interest_expense"), ("roa", "net_income"), ("ebitda", "depreciation_amortization"), ("interest_bearing_debt_to_equity", "total_debt")):
        m = met(fi, mid)
        assert m["available"] is False and m["value"] is None and miss in m["missing"] and "missing input" in m["reason"], mid
    dsc = met(fi, "debt_service_coverage")                                                   # no D&A: EBIT / debt service = 260/140, labelled estimated
    assert dsc["value"] == pytest.approx(260 / 140, abs=1e-4) and dsc["basis"] == "estimated" and "proxy" in dsc["note"]
    assert "interest_expense" in fi["missingInputs"]
    assert fi["models"]["zmijewski"]["available"] is False and "net_income" in fi["models"]["zmijewski"]["missing"]       # Zmijewski needs NI
    assert fi["models"]["altman_z2"]["available"] is True                                                                   # Z'' does not


def test_zero_or_negative_denominators_do_not_produce_numbers():
    row = {**ROW25, "total_equity": -50000, "current_liabilities": 0, "revenue": 0}
    fi = FI.compute({"risk": ds(row)}, {})
    for mid in ("roe", "debt_to_equity", "current_ratio", "gross_margin"):
        assert met(fi, mid)["value"] is None and met(fi, mid)["available"] is False, mid


def test_altman_z2_and_zmijewski_hand_calculation():
    fi = FI.compute({"risk": ds(ROW25)}, {"companyType": "smb", "industry": "Bakery"})
    z2 = 6.56 * (330 / 2100) + 3.26 * (410 / 2100) + 6.72 * (260 / 2100) + 1.05 * (850 / 1250)          # = 1.0309 + 0.6365 + 0.8320 + 0.7140 = 3.2133
    m = fi["models"]["altman_z2"]
    assert m["value"] == pytest.approx(z2, abs=1e-3) and abs(z2 - 3.2133) < 1e-3 and m["zone"] == "safe" and m["applicable"] and m["basis"] == "calculated"
    assert "6.56*WC/TA" in m["formula"] and m["reference"] and m["period"] == "2025"
    idx = -4.3 - 4.5 * (190 / 2100) + 5.7 * (1250 / 2100) - 0.004 * (950 / 620)                          # = -1.3204
    zm = fi["models"]["zmijewski"]
    assert zm["index"] == pytest.approx(idx, abs=1e-4) and abs(idx + 1.3204) < 1e-3
    p = 0.5 * (1 + math.erf(idx / math.sqrt(2))) if decision_logic.is_v2() else 1 / (1 + math.exp(-idx))   # link as configured for the Risk Agent adapter
    assert zm["probability"] == pytest.approx(p, abs=1e-4) and zm["zone"] == ("distress-likely" if p >= 0.5 else "watch band (20-50%)" if p >= 0.2 else "distress-unlikely")      # logistic link gives 0.2107 -> watch band


def test_zmijewski_index_matches_the_frozen_risk_agent_adapter():
    from global_markets.distress import distress_agent
    from global_markets.models import GlobalCompany
    c = GlobalCompany(country="NO", exchange="OSE", currency="NOK", ticker="X", name="X", sector="Industrials", current_assets=950000.0, current_liabilities=620000.0, retained_earnings=410000.0,
                      operating_income=260000.0, total_assets=2100000.0, total_liabilities=1250000.0, total_equity=850000.0, net_income=190000.0, interest_expense=38000.0, revenue=3400000.0)
    a = distress_agent(c)
    fi = FI.compute({"risk": ds(ROW25)}, {})
    assert fi["models"]["zmijewski"]["index"] == pytest.approx(a.zmijewski_index, abs=1e-4)
    assert fi["models"]["altman_z2"]["value"] == pytest.approx(a.altman_z_double_prime, abs=1e-4)


@pytest.mark.parametrize("profile", [{"sector": "Banking"}, {"industry": "Life insurance"}, {"sector": "Financials", "industry": "Asset management"}, {"sic": "6021"},
                                     {"companyType": "listed", "listing": {"sector": "Insurance"}}])
def test_bankruptcy_models_are_not_applied_to_banks_insurers_and_financial_institutions(profile):
    fi = FI.compute({"risk": ds(ROW25)}, profile)
    assert fi["classification"]["financialInstitution"] is True
    for k in ("altman_z", "altman_z2", "zmijewski"):
        m = fi["models"][k]
        assert m["applicable"] is False and m["available"] is False and m["value"] is None and m["zone"] is None
        assert "not applied to banks, insurers" in m["reason"] and fi["classification"]["financialReason"] in m["reason"] and m["reference"]
    assert met(fi, "current_ratio")["available"]                                             # plain ratios are still shown, labelled by the table


def test_listed_company_without_sector_text_and_leveraged_16x_is_treated_as_financial_but_an_smb_is_not():
    lev = {**ROW25, "total_assets": 16 * 850000, "total_liabilities": 15 * 850000}
    assert FI.compute({"risk": ds(lev)}, {"companyType": "listed"})["classification"]["financialInstitution"] is True
    assert FI.compute({"risk": ds(lev)}, {"companyType": "smb"})["classification"]["financialInstitution"] is False        # a thinly capitalised SMB is not a bank
    assert FI.compute({"risk": ds(ROW25)}, {"sector": "Financial consulting for small firms"})["classification"]["financialInstitution"] is True      # documented keyword rule


def test_applicability_table_documents_all_three_models():
    t = {m["model"]: m for m in FI.MODEL_APPLICABILITY}
    assert set(t) == {"altman_z", "altman_z2", "zmijewski"}
    for m in t.values():
        assert any("banks, insurers" in x for x in m["notAppliedTo"]) and m["inputs"] and m["zones"] and m["reference"]
    doc = open(os.path.join(os.path.dirname(__file__), "..", "..", "docs", "SMB_FINANCIAL_INTELLIGENCE.md"), encoding="utf-8").read()
    for m in t.values():
        assert m["name"] in doc


def test_original_altman_z_only_for_listed_manufacturers_with_market_value_in_the_same_currency():
    smb = FI.compute({"risk": ds(ROW25)}, {"companyType": "smb", "industry": "Manufacturing"})
    assert smb["models"]["altman_z"]["applicable"] is False and "only used for publicly listed" in smb["models"]["altman_z"]["reason"]
    retail = FI.compute({"risk": ds({**ROW25, "market_value_equity": 1500000})}, {"companyType": "listed", "sector": "Retail"})
    assert retail["models"]["altman_z"]["applicable"] is False and "manufacturer" in retail["models"]["altman_z"]["reason"]
    prof = {"companyType": "listed", "sector": "Industrials", "industry": "Machinery manufacturing"}
    ok = FI.compute({"risk": ds({**ROW25, "market_value_equity": 1500000})}, prof)["models"]["altman_z"]
    z = 1.2 * 330 / 2100 + 1.4 * 410 / 2100 + 3.3 * 260 / 2100 + 0.6 * 1500 / 1250 + 3400 / 2100          # 0.1886+0.2733+0.4086+0.72+1.6190 = 3.2095
    assert ok["applicable"] and ok["available"] and ok["value"] == pytest.approx(z, abs=1e-3) and abs(z - 3.2095) < 1e-3 and ok["zone"] == "safe"
    public = {"market": {"marketCap": {"value": 1500000, "currency": "NOK", "asOf": "2026-12-01", "source": "exchange"}}}
    via_cap = FI.compute({"risk": ds(ROW25)}, prof, public)["models"]["altman_z"]
    assert via_cap["available"] and via_cap["value"] == pytest.approx(z, abs=1e-3) and "market capitalisation as of 2026-12-01" in via_cap["marketValueSource"]
    usd = FI.compute({"risk": ds(ROW25)}, prof, {"market": {"marketCap": {"value": 1500000, "currency": "USD"}}})["models"]["altman_z"]
    assert usd["available"] is False and "no currency conversion" in usd["reason"]                       # currency never silently converted
    none = FI.compute({"risk": ds(ROW25)}, prof, {})["models"]["altman_z"]
    assert none["available"] is False and "market value of equity" in none["reason"]


def test_listed_company_uses_official_statements_when_it_has_no_internal_risk_data_and_labels_them():
    public = {"statements": {"annual": [
        {"period": "2024", "currency": "NOK", "kind": "official", "source": "ESEF", "retrievedAt": "2026-12-20", "items": {"Revenues": 3000000, "assets": 2000000, "liabilities": 1200000}},
        {"period": "2025", "currency": "NOK", "kind": "official", "source": "ESEF", "retrievedAt": "2026-12-20",
         "items": {"revenue": 3400000, "operating_income": 260000, "net_income": 190000, "total_assets": 2100000, "total_liabilities": 1250000, "total_equity": 850000,
                   "current_assets": 950000, "current_liabilities": 620000, "retained_earnings": 410000}}]}}
    fi = FI.compute({}, {"companyType": "listed", "sector": "Industrials"}, public)
    assert fi["available"] and fi["origin"] == "official" and fi["period"] == "2025" and "official annual statements" in fi["inputSource"]
    assert met(fi, "operating_margin")["origin"] == "official" and met(fi, "operating_margin")["value"] == pytest.approx(260 / 3400, abs=1e-4)
    assert fi["models"]["altman_z2"]["value"] == pytest.approx(3.2133, abs=1e-3)
    # an SMB profile never reads the public section
    smb = FI.compute({}, {"companyType": "smb"}, public)
    assert smb["available"] is False and smb["reason"] == "no_financial_statement_figures" and "listed" not in smb


def test_listed_extras_are_passed_through_labelled_read_only_and_contain_no_internal_figure():
    public = {"ratios": {"eps": {"value": 4.2, "basis": "provider", "period": "2025"}, "pe": {"unavailable": True, "reason": "no price"}, "pb": {"value": 1.8, "basis": "calculated", "inputs": {"price": 10}}},
              "market": {"price": {"value": 55.5, "currency": "NOK", "asOf": "2026-12-28", "source": "x"}, "marketCap": {"value": 9e9, "currency": "NOK"}, "performance": {"1y": 12.5, "3y": None}},
              "sector": {"name": "Industrials", "comparison": {"pe": {"company": 12, "median": 14}}},
              "signals": {"agentConsensus": {"vote": 0.2}, "risk": {"band": "low"}}}
    before = copy.deepcopy(public)
    fi = FI.compute({"risk": ds(ROW25)}, {"companyType": "listed", "sector": "Industrials"}, public)
    assert public == before                                                                          # read only
    L = fi["listed"]
    by = {m["id"]: m for m in L["metrics"]}
    assert by["eps"]["value"] == 4.2 and by["eps"]["basis"] == "provider" and by["pb"]["basis"] == "calculated" and by["pe"]["available"] is False and by["pe"]["reason"] == "no price"
    assert by["evEbitda"]["available"] is False and "not provided" in by["evEbitda"]["reason"] and by["dividendYield"]["available"] is False
    assert L["market"]["price"]["value"] == 55.5 and L["market"]["performance"]["1y"] == 12.5 and L["sectorComparison"]["comparison"]["pe"]["median"] == 14
    assert L["signals"]["label"] == FI.PUBLIC_SIGNAL_LABEL and L["signals"]["readOnly"] and L["signals"]["agentConsensus"]["vote"] == 0.2
    blob = json.dumps(L)
    for secret in ("190000", "3400000", "260000", "850000"):                                       # internal statement figures never appear in the public block
        assert secret not in blob
    assert "listed" not in FI.compute({"risk": ds(ROW25)}, {"companyType": "private"}, public)


def test_cash_flow_block_uses_the_cashflow_module_and_cash_conversion_hand_calculation():
    cf = D.validated_rows()["cashflow"]
    fi = FI.compute({"risk": ds(*[r for r in D.validated_rows()["risk"]]), "cashflow": ds(*cf)}, {"companyType": "smb"})
    cb = fi["cashFlow"]
    assert cb["available"] and cb["summary"]["closingCash"] == 260000 and cb["source"] == "cashflow module"
    conv = next(m for m in cb["metrics"] if m["id"] == "cash_conversion")
    assert conv["value"] == pytest.approx((260000 - 80000) / 190000, abs=1e-4) and conv["inputs"]["operating_cf"] == 180000      # 12 months' operating cash flow / 2025 net income
    part = FI.compute({"risk": ds(*D.validated_rows()["risk"]), "cashflow": ds(*cf[:11])}, {})["cashFlow"]
    assert next(m for m in part["metrics"] if m["id"] == "cash_conversion")["available"] is False
    assert FI.compute({"risk": ds(ROW25)}, {})["cashFlow"] is None                                 # no cash flow data: nothing substituted from profit


def test_sample_data_is_not_mixed_with_real_data_and_attach_is_additive():
    real = ds({**ROW25, "revenue": 1})
    demo = ds(ROW25, source="demo")
    assert met(FI.compute({"risk": real}, {}), "asset_turnover")["inputs"]["revenue"] == 1
    res = {"module": "risk", "years": [1]}
    out = FI.attach(res, {"risk": ds(ROW25)}, {"companyType": "smb"}, None)
    assert out is res and res["years"] == [1] and res["financialIntelligence"]["available"] is True
    bad = FI.attach({"module": "risk"}, {"risk": {"rows": "oops", "confirmed": True}}, {}, None)
    assert bad["financialIntelligence"]["available"] is False and bad["financialIntelligence"]["reason"] == "calculation_error"
    assert FI.compute({"risk": demo}, {})["available"]


def test_currency_follows_the_statement_row_then_the_profile():
    assert FI.compute({"risk": ds({**ROW25, "currency": "SEK"})}, {"currency": "NOK"})["currency"] == "SEK"
    row = {k: v for k, v in ROW25.items() if k != "currency"}
    assert FI.compute({"risk": ds(row)}, {"currency": "NOK"})["currency"] == "NOK"
    assert met(FI.compute({"risk": ds({**ROW25, "currency": "SEK"})}, {}), "working_capital")["currency"] == "SEK"


# ---------------------------------------------------------------- route: scoped, isolated, additive
@pytest.fixture()
def client(monkeypatch, tmp_path):
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path / "gdata"))
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv(st.KEY_ENV, str(k))
    monkeypatch.delenv("BIAP_AUTH_JWT_SECRET", raising=False)
    from global_api_server import app
    return TestClient(app)


B = "/global/smb"
A, C = {"Authorization": "Bearer tenant-a"}, {"Authorization": "Bearer tenant-c"}


def test_route_returns_own_company_only_and_requires_a_token(client, monkeypatch):
    assert client.get(f"{B}/financial-intel").status_code == 401
    assert client.put(f"{B}/datasets/risk", headers=A, json={"rows": [ROW25, ROW24], "source": "manual", "confirmed": True}).json()["saved"]
    a = client.get(f"{B}/financial-intel", headers=A).json()
    assert a["available"] and met(a, "roa")["value"] == pytest.approx(190 / 2100, abs=1e-4)
    c = client.get(f"{B}/financial-intel", headers=C).json()                                        # another account: nothing of A's figures
    assert c["available"] is False and "190000" not in json.dumps(c) and "2100000" not in json.dumps(c)
    assert client.get(f"{B}/financial-intel", headers={**A, "X-BIAP-Company": "c12345678"}).status_code == 404         # a company that is not the caller's
    monkeypatch.delenv("SMB_MODULES_ENABLED")
    assert client.get(f"{B}/financial-intel", headers=A).status_code == 404


def test_route_isolates_company_profiles_of_one_account(client):
    other = client.post(f"{B}/companies", headers=A, json={"name": "Second AS", "currency": "SEK"}).json()
    cid = other.get("id") or other["company"]["id"]
    client.put(f"{B}/datasets/risk", headers=A, json={"rows": [ROW25], "source": "manual", "confirmed": True})
    assert client.get(f"{B}/financial-intel", headers=A).json()["available"] is True
    assert client.get(f"{B}/financial-intel", headers={**A, "X-BIAP-Company": cid}).json()["available"] is False


def test_the_risk_fields_added_for_intelligence_are_optional_and_listed():
    cols = {c.name: c for c in MODULES["risk"].columns}
    for k in ("depreciation_amortization", "total_debt", "market_value_equity"):
        assert k in cols and not cols[k].required
