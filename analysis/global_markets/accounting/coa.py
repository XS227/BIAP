"""Tenant chart of accounts + VAT-code table. The default is a SAMPLE for tests/first run (Norwegian-style); a tenant replaces it with its own."""
from __future__ import annotations

SAFT_CODES = "https://github.com/Skatteetaten/saf-t (Standard Tax Codes)"
ASSET_RULE = "https://www.skatteetaten.no/bedrift-og-organisasjon/skatt/skattemelding-naringsdrivende/fradrag/kontor-bil-og-utstyr/anskaffelser/ and skatteloven § 14-40"


def _exp(name, *keywords, capital=False):
    return {"name": name, "type": "expense", "keywords": list(keywords), "capitalCandidate": capital}


# Norwegian SAMPLE DEFAULTS approved by the owner on 12 Dec 2026. Not mandatory: every account, VAT code and limit is tenant-configurable.
# "approved": False marks entries the owner has not approved (kept or added by the developer).
SAMPLE_CHART = {
    "name": "SAMPLE chart (replace with the tenant's own)",
    "accounts": {
        "1250": {"name": "Inventar og utstyr (anleggsmiddel)", "type": "asset", "approved": False, "accountantReview": True},   # default kept by the owner, tenant-configurable
        "2400": {"name": "Accounts payable (leverandørgjeld)", "type": "liability"},
        "2710": {"name": "Input VAT (inngående merverdiavgift)", "type": "liability"},
        "6300": {**_exp("Rent and premises", "rent", "lease", "leie", "premises"), "approved": False},
        "6420": _exp("Leie datasystemer", "software", "saas", "license", "licence", "subscription", "abonnement", "programvare", "lisens", "cloud", "hosting"),
        "6500": _exp("Motordrevet verktøy", "bormaskin", "drill", "elektroverktøy", "power tool", capital=True),
        "6510": _exp("Håndverktøy", "håndverktøy", "hand tool", capital=True),
        "6540": _exp("Inventar", "inventar", "møbler", "furniture", "chair", "desk", "stol", "skrivebord", capital=True),
        "6800": _exp("Kontorrekvisita", "kontorrekvisita", "rekvisita", "office supplies", "stationery", "papir", "paper", capital=True),
        "6810": _exp("Datakostnad", "datakostnad", "it support", "it services", "it-tjenester", capital=True),
        "7140": {**_exp("Travel expenses", "travel", "reise", "flight", "hotel", "taxi"), "approved": False},
        "7320": {**_exp("Advertising", "advert", "reklame", "marketing"), "approved": False},
        "7740": _exp("Øredifferanser"),
        "7770": _exp("Bank- og kortgebyr", "bankgebyr", "kortgebyr", "bank fee", "card fee", "bank charges"),
        "7790": _exp("Annen kostnad", capital=True),
    },
    "payableAccount": "2400", "roundingAccount": "7740", "fixedAssetAccount": "1250",
    "jurisdiction": "NO",           # VAT of a supplier in another country is never booked as input VAT automatically
    "inputVatAccount": "2710",   # tenant default; VAT codes themselves carry no ledger account (a code may override with "account")
    "vatCodes": {
        "1": {"rate": 25, "kind": "input", "verified": True, "source": SAFT_CODES, "note": "input VAT, regular rate"},
        "11": {"rate": 15, "kind": "input", "verified": True, "source": SAFT_CODES, "note": "input VAT, middle rate"},
        "13": {"rate": 12, "kind": "input", "verified": True, "source": SAFT_CODES, "note": "input VAT, low rate"},
        "0": {"rate": 0, "kind": "none", "verified": True, "source": SAFT_CODES, "note": "no VAT treatment"},
        # sales side: in the table for review only (sales invoices are not modelled; a purchase line cannot use them)
        "3": {"rate": 25, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "output VAT, regular rate"},
        "31": {"rate": 15, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "output VAT, middle rate"},
        "32": {"rate": 11.11, "kind": "output", "verified": False, "source": SAFT_CODES, "note": "output VAT, raw fish: code confirmed, percentage NOT confirmed"},
        "33": {"rate": 12, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "output VAT, low rate"},
        "5": {"rate": 0, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "domestic sales exempt from VAT"},
        "51": {"rate": 0, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "domestic sales with reverse charge"},
        "52": {"rate": 0, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "export of goods and services"},
        "6": {"rate": 0, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "turnover outside the VAT Act"},
        "7": {"rate": 0, "kind": "output", "verified": True, "source": SAFT_CODES, "note": "no VAT treatment (revenue)"},
    },
    # date-effective capitalisation limits (tenant-configurable); a line at or above the limit, or long-lived, goes to the accountant
    "capitalisation": [
        {"from": None, "threshold": 15000, "minLifeYears": 3, "currency": "NOK", "verified": True, "source": ASSET_RULE},
        {"from": "2024-01-01", "threshold": 30000, "minLifeYears": 3, "currency": "NOK", "verified": True, "source": ASSET_RULE},
    ],
    "isSample": True,
}


def input_vat_account(chart: dict, code) -> str | None:
    return ((chart.get("vatCodes") or {}).get(code) or {}).get("account") or chart.get("inputVatAccount")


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
        if v.get("kind") == "input" and (v.get("account") or chart.get("inputVatAccount")) not in acc:
            errs.append(f"VAT code {code}: account {v.get('account') or chart.get('inputVatAccount')} not in chart")
    return errs
