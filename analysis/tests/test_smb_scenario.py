"""What-if Simulation on the Fjordbakeri AS fixtures through the real route. Expected values are hand arithmetic on the raw fixture figures."""
import glob
import hashlib
import os
import re

from global_markets.smb.fields import ORDER
from test_smb_e2e_fixtures import A, B, C, R25, client, near, put_csv, z2  # noqa: F401


def load_all(client, headers=A):
    client.put(f"{B}/profile", headers=headers, json={"currency": "NOK"})
    for m in ORDER:
        assert put_csv(client, m, headers)["saved"], m


def sim(client, changes, headers=A):
    return client.post(f"{B}/scenario", headers=headers, json={"changes": changes})


def by(r, metric):
    return next(d for d in r["delta"] if d["metric"] == metric)


def store_fingerprint():
    root = os.environ["BIAP_GLOBAL_DATA_DIR"]
    return {p: hashlib.sha256(open(p, "rb").read()).hexdigest() for p in sorted(glob.glob(root + "/**/*", recursive=True)) if os.path.isfile(p)}


def test_kpi_price_volume_cost_by_hand_and_labelled_simulation(client):
    load_all(client)
    r = sim(client, {"priceChangePct": 10, "volumeChangePct": -5, "costChangePct": 4}).json()
    assert r["simulation"] is True and r["label"] == "Simulation: not your real data" and r["unchanged"] == "saved data was not modified"
    rev1 = 197200 * 1.10 * 0.95
    cost1 = 140500 * 1.04
    near(by(r, "Revenue")["scenario"], rev1, 1e-2)
    assert by(r, "Revenue")["baseline"] == 197200 and by(r, "Costs")["baseline"] == 140500
    near(by(r, "Costs")["scenario"], cost1, 1e-2)
    near(by(r, "Revenue minus entered costs")["scenario"], rev1 - cost1, 1e-2)
    near(by(r, "Margin")["scenario"], (rev1 - cost1) / rev1 * 100, 6e-3)
    assert by(r, "Costs")["direction"] == "worse" and by(r, "Revenue")["direction"] == "better"          # costs up is worse
    near(r["baseline"]["kpi"]["marginPct"], (197200 - 140500) / 197200 * 100, 6e-3)
    assert r["baseline"]["kpi"]["period"] == "2026-03"
    assert any("volume change does not change costs" in a for a in r["assumptions"])
    assert r["assumptions"] and r["currency"] == "NOK"


def test_margin_change_sets_costs_from_the_margin(client):
    load_all(client)
    r = sim(client, {"marginChangePct": 2}).json()
    m0 = (197200 - 140500) / 197200
    near(by(r, "Margin")["scenario"], (m0 + 0.02) * 100, 6e-3)
    near(by(r, "Costs")["scenario"], 197200 * (1 - m0 - 0.02), 1e-2)
    assert by(r, "Revenue")["change"] == 0
    # pricing: new price keeps the unit cost margin 2 points higher
    near(by(r, "Pricing revenue")["scenario"], 220000, 1e-6)
    haircut_p, colour_p = 162000 / 260, 1450
    base_con = (162000 - 210 * 260) + (1450 - 520) * 40
    near(by(r, "Pricing contribution")["baseline"], base_con, 1e-2)
    exp = (haircut_p * (0.02 + (haircut_p - 210) / haircut_p)) * 260 + colour_p * (0.02 + (colour_p - 520) / colour_p) * 40
    near(by(r, "Pricing contribution")["scenario"], exp, 1e-2)


def test_pricing_price_and_volume_by_hand(client):
    load_all(client)
    r = sim(client, {"priceChangePct": 5, "volumeChangePct": -10}).json()
    rev0 = 650 * 120 + 600 * 140 + 1450 * 40
    assert rev0 == 220000
    near(by(r, "Pricing revenue")["baseline"], 220000, 1e-6)
    near(by(r, "Pricing revenue")["scenario"], 220000 * 1.05 * 0.9, 1e-2)
    con0 = (650 * 120 + 600 * 140 - 210 * 260) + (1450 - 520) * 40                                       # 107400 + 37200
    near(by(r, "Pricing contribution")["baseline"], con0, 1e-2)
    con1 = ((650 * 120 + 600 * 140) * 1.05 - 210 * 260) * 0.9 + ((1450 * 1.05 - 520) * 40) * 0.9
    near(by(r, "Pricing contribution")["scenario"], con1, 1e-1)


def test_ad_budget_roas_constant_and_not_called_profit(client):
    load_all(client)
    r = sim(client, {"adBudgetChangePct": 25}).json()
    near(by(r, "Ad spend")["scenario"], 12000 * 1.25, 1e-6)
    near(by(r, "Attributed revenue (channels with revenue)")["baseline"], 36000 + 15400, 1e-6)
    near(by(r, "Attributed revenue (channels with revenue)")["scenario"], (36000 + 15400) * 1.25, 1e-6)
    roas = by(r, "ROAS (constant by assumption; not a profit figure)")
    near(roas["baseline"], 51400 / 12000, 1e-3), near(roas["scenario"], 51400 / 12000, 1e-3)
    assert any("ROAS of each channel stays constant" in a for a in r["assumptions"])
    assert any(u["what"] == "Profit effect of the ad budget change" for u in r["unavailable"])
    assert "profit" not in " ".join(d["metric"] for d in r["delta"]).replace("not a profit figure", "")
    assert "kpi" not in r["baseline"]                                                                    # nothing else was changed


def test_cash_and_debt_recompute_ratios_on_a_copy(client):
    load_all(client)
    r = sim(client, {"cashChange": -100000, "debtChange": 150000}).json()
    ca, cl, cash, ta, tl = 950000 - 100000, 620000, 260000 - 100000, 2100000 - 100000, 1250000 + 150000
    near(by(r, "Current ratio")["scenario"], ca / cl, 1e-3)
    near(by(r, "Cash ratio")["scenario"], cash / cl, 1e-3)
    near(by(r, "Quick ratio")["scenario"], (ca - 180000) / cl, 1e-3)
    near(by(r, "Liabilities / total assets")["scenario"], tl / ta * 100, 6e-3)
    near(by(r, "Liabilities / equity")["scenario"], tl / 850000, 1e-3)
    f = dict(R25, ca=ca, ta=ta, tl=tl)
    z_new = z2(f)
    zd = next(d for d in r["delta"] if d["metric"].startswith("Altman Z''"))
    near(zd["baseline"], z2(R25), 1e-3), near(zd["scenario"], z_new, 1e-3)
    assert "not a guarantee against bankruptcy" in zd["metric"] and zd["direction"] == "worse"
    assert r["baseline"]["risk"]["zone"] == "safe" and r["scenario"]["risk"]["zone"] in ("safe", "grey")
    assert by(r, "Liabilities / total assets")["direction"] == "worse" and by(r, "Current ratio")["direction"] == "worse"
    assert any("not rebalanced" in a for a in r["assumptions"])


def test_the_saved_data_is_untouched_byte_for_byte(client):
    load_all(client)
    before = store_fingerprint()
    ds_before = [client.get(f"{B}/datasets/{m}", headers=A).json() for m in ORDER]
    for ch in ({"priceChangePct": 10}, {"adBudgetChangePct": 50, "cashChange": 5000}, {"volumeChangePct": 30, "costChangePct": -10}, {"debtChange": -100000}):
        assert sim(client, ch).status_code == 200
    assert sim(client, {"priceChangePct": -100}).status_code == 422                                      # refused requests save nothing either
    assert store_fingerprint() == before
    assert [client.get(f"{B}/datasets/{m}", headers=A).json() for m in ORDER] == ds_before
    assert client.get(f"{B}/profile", headers=A).json()["profile"]["currency"] == "NOK"


def test_nonsense_is_refused(client):
    load_all(client)
    for ch in ({"priceChangePct": -100}, {"priceChangePct": -150}, {"volumeChangePct": -100}, {"costChangePct": -100}, {"adBudgetChangePct": -101}, {"priceChangePct": 5000},
               {"marginChangePct": 150}, {}, {"priceChangePct": 0}, {"costChangePct": 5, "marginChangePct": 1}, {"cashChange": 1e15}):
        r = sim(client, ch)
        assert r.status_code == 422, ch
    assert client.post(f"{B}/scenario", headers=A, json={"changes": {"priceChangePct": "abc"}}).status_code == 422
    assert client.post(f"{B}/scenario", headers=A, json={}).status_code == 422
    assert sim(client, {"adBudgetChangePct": -100}).status_code == 200                                    # stopping the ads completely is a meaningful scenario


def test_missing_data_goes_to_unavailable_never_to_zero(client):
    client.put(f"{B}/profile", headers=A, json={"currency": "NOK"})
    r = sim(client, {"priceChangePct": 10, "adBudgetChangePct": 10, "cashChange": 1000}).json()
    assert r["delta"] == [] and r["baseline"] == {} and r["scenario"] == {}
    whys = {u["what"]: u["why"] for u in r["unavailable"]}
    assert whys["Ad budget change"] == "No campaign data saved." and whys["Cash or debt change"] == "No financial health data saved."
    assert whys["Price, volume, cost or margin change"] == "No KPI or pricing data saved." and len(r["unavailable"]) == 3
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "1000"}]})
    r = sim(client, {"priceChangePct": 10}).json()
    near(by(r, "Revenue")["scenario"], 1100, 1e-6)
    assert [d["metric"] for d in r["delta"]] == ["Revenue"] and any("Costs are not entered" in u["why"] for u in r["unavailable"])


def test_cash_change_that_would_make_cash_negative_is_not_computed(client):
    load_all(client)
    r = sim(client, {"cashChange": -300000}).json()
    assert not r["delta"] and any("negative" in u["why"] for u in r["unavailable"])
    r = sim(client, {"debtChange": -1250000}).json()
    assert not r["delta"] and any("liabilities" in u["why"] for u in r["unavailable"])


def test_partially_costed_pricing_is_reported(client):
    client.put(f"{B}/datasets/pricing", headers=A, json={"rows": [{"product": "X", "price": "100", "quantity": "10", "unit_cost": "60"}, {"product": "Y", "price": "50", "quantity": "4"}]})
    r = sim(client, {"priceChangePct": 10}).json()
    near(by(r, "Pricing revenue")["scenario"], (1000 + 200) * 1.1, 1e-6)
    near(by(r, "Pricing contribution")["baseline"], 400, 1e-6)
    near(by(r, "Pricing contribution")["scenario"], (110 - 60) * 10, 1e-6)
    assert any("Y" in u["what"] and "unit cost" in u["why"] for u in r["unavailable"])


def test_sample_is_flagged_and_real_data_wins(client):
    demo = client.get(f"{B}/demo/kpi", headers=A).json()["rows"]
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": demo, "source": "demo"})
    r = sim(client, {"priceChangePct": 10}).json()
    assert r["sample"] is True and any("SAMPLE" in a for a in r["assumptions"])
    client.delete(f"{B}/datasets/kpi", headers=A)
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "500", "costs": "400"}]})
    r = sim(client, {"priceChangePct": 10}).json()
    assert r["sample"] is False and by(r, "Revenue")["baseline"] == 500


def test_tenant_isolation_and_auth(client):
    load_all(client)
    assert client.post(f"{B}/scenario", json={"changes": {"priceChangePct": 10}}).status_code == 401
    r = sim(client, {"priceChangePct": 10}, C).json()
    assert r["baseline"] == {} and r["delta"] == [] and r["unavailable"]
    assert not re.search(r"confiden", str(sim(client, {"priceChangePct": 10}).json()), re.I)
