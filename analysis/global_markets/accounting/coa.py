"""Tenant chart of accounts + VAT-code table. The default is a SAMPLE for tests/first run (Norwegian-style); a tenant replaces it with its own."""
from __future__ import annotations

SAMPLE_CHART = {
    "name": "SAMPLE chart (replace with the tenant's own)",
    "accounts": {
        "2400": {"name": "Accounts payable (leverandørgjeld)", "type": "liability"},
        "2710": {"name": "Input VAT (inngående merverdiavgift)", "type": "liability"},
        "6300": {"name": "Rent and premises", "type": "expense", "keywords": ["rent", "lease", "leie", "premises"]},
        "6500": {"name": "Tools and small equipment", "type": "expense", "keywords": ["tool", "verktøy", "equipment", "utstyr"]},
        "6540": {"name": "Office supplies", "type": "expense", "keywords": ["office", "kontor", "paper", "papir", "stationery"]},
        "6800": {"name": "Office services and software", "type": "expense", "keywords": ["software", "license", "subscription", "abonnement", "cloud", "hosting"]},
        "7140": {"name": "Travel expenses", "type": "expense", "keywords": ["travel", "reise", "flight", "hotel", "taxi"]},
        "7320": {"name": "Advertising", "type": "expense", "keywords": ["advert", "reklame", "marketing"]},
        "7790": {"name": "Other operating expenses", "type": "expense", "keywords": []},
        "7770": {"name": "Rounding", "type": "expense", "keywords": []},
    },
    "payableAccount": "2400", "roundingAccount": "7770",
    "vatCodes": {
        "1": {"rate": 25, "kind": "input", "account": "2710", "note": "sample code"},
        "11": {"rate": 15, "kind": "input", "account": "2710", "note": "sample code"},
        "12": {"rate": 12, "kind": "input", "account": "2710", "note": "sample code"},
        "0": {"rate": 0, "kind": "none", "account": None, "note": "no VAT"},
    },
    "isSample": True,
}


def validate_chart(chart: dict) -> list[str]:
    errs = []
    acc = chart.get("accounts")
    if not isinstance(acc, dict) or not acc:
        return ["chart has no accounts"]
    for code, a in acc.items():
        if not isinstance(a, dict) or not a.get("name") or a.get("type") not in ("asset", "liability", "equity", "income", "expense"):
            errs.append(f"account {code}: needs name and type (asset/liability/equity/income/expense)")
    if chart.get("payableAccount") not in acc:
        errs.append("payableAccount must be one of the accounts")
    for code, v in (chart.get("vatCodes") or {}).items():
        if v.get("kind") == "input" and v.get("account") not in acc:
            errs.append(f"VAT code {code}: account {v.get('account')} not in chart")
    return errs
