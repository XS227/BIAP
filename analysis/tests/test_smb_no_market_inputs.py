"""Small and medium (unlisted) company agents must work with no share price or market value, and what cannot be computed must be N/A (null with the missing inputs named), never 0 or an estimate."""
import re

from global_markets.smb import modules
from global_markets.smb.fields import MODULES, ORDER

MARKET_WORDS = re.compile(r"market[_ ]?(cap|value)|share[_ ]?price|stock[_ ]?price|ticker|beta|shares?_outstanding|dividend_yield|p_?e\b|ev_?ebitda", re.I)

# The only market field: optional, listed companies only (Altman Z with market value). Every other path works without it (tests below).
OPTIONAL_LISTED_ONLY = {("risk", "market_value_equity")}


def test_no_module_asks_for_a_share_price_or_market_value():
    for mid in ORDER:
        for col in MODULES[mid].columns:
            if (mid, col.name) in OPTIONAL_LISTED_ONLY:
                assert col.required is False, (mid, col.name)               # My Company V2: an optional field for a listed company; never required
                continue
            assert not MARKET_WORDS.search(col.name), (mid, col.name)
            assert not MARKET_WORDS.search(getattr(col, "label", "") or ""), (mid, col.name)


def test_financial_health_with_only_two_figures_gives_na_with_named_inputs_not_zero():
    out = modules.compute("risk", [{"period": "2025", "currency": "NOK", "total_assets": 1000.0, "total_liabilities": 600.0}])
    year = out["years"][0]
    assert year["altman"]["available"] is False and year["altman"]["value"] is None and year["altman"]["zone"] is None
    assert {"current_assets", "retained_earnings", "operating_income", "total_equity"} <= set(year["altman"]["missing"])
    for r in year["ratios"]:
        if not r["available"]:
            assert r["value"] is None and r["missing"], r["id"]            # N/A always names what is missing
        else:
            assert r["value"] is not None
    assert any(not r["available"] for r in year["ratios"])


def test_full_statement_gives_a_score_without_any_market_field():
    row = {"period": "2025", "currency": "NOK", "current_assets": 500.0, "current_liabilities": 300.0, "retained_earnings": 200.0, "operating_income": 120.0,
           "total_assets": 1000.0, "total_liabilities": 600.0, "total_equity": 400.0}
    year = modules.compute("risk", [row])["years"][0]
    assert year["altman"]["available"] is True
    expected = 6.56 * (500 - 300) / 1000 + 3.26 * 200 / 1000 + 6.72 * 120 / 1000 + 1.05 * 400 / 600
    assert abs(year["altman"]["value"] - expected) < 1e-3


def test_app_module_id_list_equals_the_servers_field_catalogue():
    """mobile-global/src/lib/analysis-paths.ts lists the module ids used by the deep links; it must never drift from the server catalogue."""
    import pathlib
    ts = (pathlib.Path(__file__).resolve().parents[2] / "mobile-global" / "src" / "lib" / "analysis-paths.ts").read_text(encoding="utf-8")
    block = re.search(r"SMB_MODULE_IDS = \[(.*?)\]", ts, re.S).group(1)
    assert tuple(re.findall(r"'([a-z_]+)'", block)) == tuple(ORDER)
