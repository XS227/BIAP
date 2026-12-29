"""Currency list, currency lock on the profile, relabel vs convert, per-dataset currency, tenant isolation. Fjordbakeri fixtures."""
import hashlib

import pytest

from global_markets.smb import fields, importer, store as st
from test_smb_e2e_fixtures import A, B, C, client, put_csv  # noqa: F401


def uid(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:24]


def profile(client, cur, headers=A, **extra):
    return client.put(f"{B}/profile", headers=headers, json={"currency": cur, **extra})


def stored(tmp_user_headers, client):
    return None


def test_currency_list_has_the_required_codes():
    for c in ("NOK", "SEK", "DKK", "EUR", "USD", "GBP", "ISK", "CHF", "PLN", "CZK", "HUF", "RON", "BGN", "CAD", "JPY"):
        assert c in fields.CURRENCIES


def test_importer_accepts_new_currencies_and_rejects_unknown():
    rows = [{"period": "2025", "currency": "USD", "current_assets": 1, "current_liabilities": 1, "retained_earnings": 1, "operating_income": 1, "total_assets": 1,
             "total_liabilities": 1, "total_equity": 1, "revenue": 1}]
    assert importer.from_records("risk", rows, {})["ok"]
    rows[0]["currency"] = "XXX"
    out = importer.from_records("risk", rows, {})
    assert not out["ok"] and any(i["column"] == "currency" for i in out["issues"])


def test_profile_accepts_new_and_rejects_unknown_currency(client):
    assert profile(client, "GBP").status_code == 200
    assert profile(client, "XXX").status_code == 422
    assert "ISK" in client.get(f"{B}/profile", headers=A).json()["currencies"]


def test_change_without_data_is_free(client):
    profile(client, "NOK")
    assert profile(client, "SEK").status_code == 200


def test_change_with_data_needs_a_decision_and_nothing_changes(client):
    profile(client, "NOK")
    put_csv(client, "kpi")
    r = profile(client, "USD")
    assert r.status_code == 409
    body = r.json()
    assert body["needsDecision"] is True and "kpi" in body["datasets"] and body["detail"]
    assert client.get(f"{B}/profile", headers=A).json()["profile"]["currency"] == "NOK"
    assert client.get(f"{B}/datasets/kpi", headers=A).json().get("currency") == "NOK"


def test_same_currency_is_not_a_change(client):
    profile(client, "NOK")
    put_csv(client, "kpi")
    assert profile(client, "NOK", companyName="Fjordbakeri AS").status_code == 200


def test_relabel_changes_labels_only_figures_untouched(client):
    profile(client, "NOK")
    put_csv(client, "kpi")
    put_csv(client, "risk")
    before_kpi = client.get(f"{B}/datasets/kpi", headers=A).json()["rows"]
    before_risk = client.get(f"{B}/datasets/risk", headers=A).json()["rows"]
    r = profile(client, "EUR", currencyAction="relabel")
    assert r.status_code == 200
    j = r.json()
    assert j["figuresConverted"] is False and "NOT converted" in j["note"] and set(j["datasets"]) == {"kpi", "risk"}
    assert client.get(f"{B}/profile", headers=A).json()["profile"]["currency"] == "EUR"
    kpi = client.get(f"{B}/datasets/kpi", headers=A).json()
    assert kpi["rows"] == before_kpi and kpi["currency"] == "EUR" and kpi["relabelledFrom"]["currency"] == "NOK"
    risk = client.get(f"{B}/datasets/risk", headers=A).json()
    assert [{k: v for k, v in r.items() if k != "currency"} for r in risk["rows"]] == [{k: v for k, v in r.items() if k != "currency"} for r in before_risk]
    assert {r["currency"] for r in risk["rows"]} == {"EUR"}


def test_convert_multiplies_only_monetary_fields_with_the_typed_rate(client):
    profile(client, "NOK")
    put_csv(client, "kpi")
    put_csv(client, "pricing")
    put_csv(client, "unit_economics")
    put_csv(client, "journey")
    before = {m: client.get(f"{B}/datasets/{m}", headers=A).json()["rows"] for m in ("kpi", "pricing", "unit_economics", "journey")}
    rate = 0.0875
    r = profile(client, "EUR", currencyAction="convert", rate=rate)
    assert r.status_code == 200 and r.json()["figuresConverted"] is True
    after = {m: client.get(f"{B}/datasets/{m}", headers=A).json() for m in before}
    for m, money in {"kpi": ("revenue", "costs", "target_revenue"), "pricing": ("price", "unit_cost", "competitor_price"),
                     "unit_economics": ("marketing_spend", "revenue", "variable_cost")}.items():
        for b, a in zip(before[m], after[m]["rows"]):
            for f, v in b.items():
                if f in money and isinstance(v, (int, float)):
                    assert a[f] == round(v * rate + 1e-12, 2) or abs(a[f] - v * rate) <= 0.0051, (m, f, v, a[f])
                else:
                    assert a[f] == v, (m, f)                      # counts, quantities, periods, text: not multiplied
        assert after[m]["convertedFrom"]["rate"] == rate and after[m]["convertedFrom"]["currency"] == "NOK" and after[m]["currency"] == "EUR"
    assert after["journey"]["rows"] == before["journey"]                       # no monetary field: figures identical


def test_convert_requires_a_positive_typed_rate(client):
    profile(client, "NOK")
    put_csv(client, "kpi")
    assert profile(client, "EUR", currencyAction="convert").status_code == 422
    assert profile(client, "EUR", currencyAction="convert", rate=0).status_code == 422
    assert profile(client, "EUR", currencyAction="convert", rate=-2).status_code == 422
    assert client.get(f"{B}/profile", headers=A).json()["profile"]["currency"] == "NOK"
    assert "convertedFrom" not in client.get(f"{B}/datasets/kpi", headers=A).json()


def test_convert_governance_only_rows_in_the_old_currency():
    # store level, synthetic rows (marked synthetic)
    import tempfile, os, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    k = d / "k"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    s = st.CustomerStore(d / "data", k)
    s.put_profile("u1", {"currency": "NOK"})
    s.put_dataset("u1", "governance", [
        {"kpi_name": "SYNTH cash", "target": 1000.0, "current_value": 500.0, "unit": "NOK"},
        {"kpi_name": "SYNTH nps", "target": 50.0, "current_value": 40.0, "unit": "points"}], source="manual", confirmed=True, extra={"currency": "NOK"})
    s.change_currency("u1", {"currency": "EUR"}, action="convert", rate=0.1)
    rows = s.get_dataset("u1", "governance")["rows"]
    assert (rows[0]["target"], rows[0]["current_value"], rows[0]["unit"]) == (100.0, 50.0, "EUR")
    assert (rows[1]["target"], rows[1]["current_value"], rows[1]["unit"]) == (50.0, 40.0, "points")


def test_other_tenant_unaffected_and_cannot_see_decision(client):
    profile(client, "NOK", headers=A)
    profile(client, "NOK", headers=C)
    put_csv(client, "kpi", A)
    put_csv(client, "kpi", C)
    c_before = client.get(f"{B}/datasets/kpi", headers=C).json()
    assert profile(client, "EUR", headers=A, currencyAction="convert", rate=2).status_code == 200
    c_after = client.get(f"{B}/datasets/kpi", headers=C).json()
    assert c_after["rows"] == c_before["rows"] and c_after["currency"] == "NOK"
    assert client.get(f"{B}/profile", headers=C).json()["profile"]["currency"] == "NOK"


def test_dataset_currency_is_recorded_when_saved(client):
    profile(client, "SEK")
    put_csv(client, "pricing")
    assert client.get(f"{B}/datasets/pricing", headers=A).json()["currency"] == "SEK"


def test_rounding_two_decimals(client):
    profile(client, "NOK")
    r = client.put(f"{B}/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": 100.0, "costs": 33.33, "customers": 7}], "source": "manual"})
    assert r.json()["saved"]
    profile(client, "EUR", currencyAction="convert", rate=0.3333333)
    row = client.get(f"{B}/datasets/kpi", headers=A).json()["rows"][0]
    assert row["revenue"] == 33.33 and row["costs"] == 11.11 and row["customers"] == 7
