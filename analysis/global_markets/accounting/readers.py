"""Read-only accounting connectors for Tripletex and Fiken (sandbox/test only). Drafts and posting are not part of this module.

* Only GET requests reach a provider's data. The single non-GET call is the Tripletex session handshake (PUT), which creates no accounting data.
* Hosts are allow-listed: Tripletex test (``api-test.tripletex.tech``) and Fiken (``api.fiken.no``) for a company slug that the operator has listed in
  ``BIAP_FIKEN_TEST_COMPANY_SLUGS``. Tripletex production (``tripletex.no``) is refused; no code path can post, pay or change data.
* Credentials are never stored or logged. They are passed in by the caller (from the environment or the user's session), live in memory only,
  and are redacted from ``repr``. Tripletex uses a consumer token plus an employee token that are exchanged for a short-lived session token
  (it has no OAuth); Fiken uses OAuth 2.0.
* STATUS: written from the providers' public documentation and tested against recorded-shape mocks only. It has NOT been run against a real
  sandbox; endpoint paths and field names must be verified against each provider's current OpenAPI description before first use.
* No LLM, no analytics call; the only outbound traffic is to the provider the user connects.
"""
from __future__ import annotations

import base64
import os
import secrets
import time
import urllib.parse
from datetime import date
from typing import Any, Callable, Optional

TRIPLETEX_TEST = "https://api-test.tripletex.tech/v2"
FIKEN_API = "https://api.fiken.no/api/v2"
FIKEN_AUTHORIZE = "https://fiken.no/api/oauth2/authorize"          # to verify against Fiken's developer documentation
FIKEN_TOKEN = "https://fiken.no/api/oauth2/token"                   # to verify against Fiken's developer documentation
FORTNOX_API = "https://api.fortnox.se/3"
ECONOMIC_API = "https://restapi.e-conomic.com"
ALLOWED_HOSTS = {"api-test.tripletex.tech", "api.fiken.no", "fiken.no", "apps.fortnox.se", "api.fortnox.se", "restapi.e-conomic.com", "secure.e-conomic.com"}
TIMEOUT = 20.0


class ConnectorError(RuntimeError):
    """Refused or failed; the message never contains a credential."""


class Transient(ConnectorError):
    """Timeout, 429 or 5xx: retrying later may work."""


class AuthRefused(ConnectorError):
    """The provider refused or the stored access expired: the customer must connect again."""


class NotConnected(ConnectorError):
    """There is no stored connection for this provider."""


Transport = Callable[[str, str, dict, Optional[dict], Optional[dict]], tuple[int, Any]]       # (method, url, headers, params, form) -> (status, json)


def requests_transport(method: str, url: str, headers: dict, params: Optional[dict], form: Optional[dict]) -> tuple[int, Any]:
    import requests
    try:
        r = requests.request(method, url, headers=headers, params=params, data=form, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException as exc:
        raise Transient(f"request failed: {type(exc).__name__}") from exc
    try:
        body = r.json()
    except ValueError:
        body = None
    return r.status_code, body


def _check(method: str, url: str, *, handshake: bool = False) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ConnectorError("host is not on the sandbox allow-list")
    if method != "GET" and not handshake:
        raise ConnectorError("read-only connector: only GET is allowed")


class _Secret:
    """Holds a credential in memory; never printed."""
    __slots__ = ("_v", "expires")

    def __init__(self, value: str, ttl: Optional[float] = None):
        self._v, self.expires = value, (time.time() + ttl if ttl else None)

    def get(self) -> str:
        if self.expires and time.time() >= self.expires:
            raise ConnectorError("session expired; reconnect")
        return self._v

    def __repr__(self) -> str:
        return "<secret>"

    __str__ = __repr__


def _status(status: int) -> None:
    if status == 429 or status >= 500:
        raise Transient(f"provider answered HTTP {status}")
    if status in (401, 403):
        raise AuthRefused(f"provider refused access (HTTP {status}); reconnect with valid permission")
    if status >= 400:
        raise ConnectorError(f"provider answered HTTP {status}")


# ---------------------------------------------------------------- Tripletex
class TripletexReader:
    provider = "tripletex"

    def __init__(self, consumer_token: str, employee_token: str, *, transport: Transport = requests_transport, base: str = TRIPLETEX_TEST) -> None:
        if urllib.parse.urlsplit(base).hostname != "api-test.tripletex.tech":
            raise ConnectorError("only the Tripletex test environment is allowed")
        self._consumer, self._employee = _Secret(consumer_token), _Secret(employee_token)
        self._session: Optional[_Secret] = None
        self.base, self._t = base.rstrip("/"), transport

    def open_session(self, days: int = 1) -> None:
        expiry = date.fromordinal(date.today().toordinal() + max(1, min(days, 7))).isoformat()
        url = f"{self.base}/token/session/:create"
        _check("PUT", url, handshake=True)
        status, body = self._t("PUT", url, {"Accept": "application/json"},
                               {"consumerToken": self._consumer.get(), "employeeToken": self._employee.get(), "expirationDate": expiry}, None)
        _status(status)
        token = ((body or {}).get("value") or {}).get("token")
        if not token:
            raise ConnectorError("provider did not return a session")
        self._session = _Secret(token, ttl=3600)

    def _get(self, path: str, params: Optional[dict] = None) -> Any:
        if self._session is None:
            raise ConnectorError("open_session() first")
        url = f"{self.base}{path}"
        _check("GET", url)
        auth = base64.b64encode(f"0:{self._session.get()}".encode()).decode()
        status, body = self._t("GET", url, {"Authorization": f"Basic {auth}", "Accept": "application/json"}, params, None)
        _status(status)
        return body

    def companies(self) -> list[dict]:
        """The employee's own company (read only). Path and field names follow the public docs and are to be verified on a real test account."""
        who = ((self._get("/token/session/>whoAmI") or {}).get("value")) or {}
        cid = who.get("companyId")
        if cid is None:
            return []
        c = ((self._get(f"/company/{int(cid)}") or {}).get("value")) or {}
        return [{"id": str(cid), "name": c.get("name") or "", "orgNumber": c.get("organizationNumber") or None}]

    def accounts(self) -> list[dict]:
        body = self._get("/ledger/account", {"count": 1000, "fields": "number,name"}) or {}
        return [{"code": str(v["number"]), "name": v.get("name", "")} for v in body.get("values", []) if v.get("number") is not None]

    def balances(self, date_from: str, date_to: str) -> list[dict]:
        """Closing balance per account for the period. Field names follow the provider's balance sheet endpoint and are to be verified on a real sandbox."""
        body = self._get("/balanceSheet", {"dateFrom": date_from, "dateTo": date_to, "count": 1000}) or {}
        out = []
        for v in body.get("values", []):
            acc, bal = (v.get("account") or {}), v.get("balanceOut")
            if acc.get("number") is not None and bal is not None:
                out.append({"code": str(acc["number"]), "name": acc.get("name", ""), "balance": float(bal)})
        return out


# ---------------------------------------------------------------- Fiken (OAuth 2.0)
def allowed_fiken_slugs() -> set[str]:
    return {s.strip() for s in os.environ.get("BIAP_FIKEN_TEST_COMPANY_SLUGS", "").split(",") if s.strip()}


class FikenOAuth:
    """Authorization-code flow. The client secret comes from the caller (environment); tokens are returned to the caller, never written anywhere."""

    def __init__(self, client_id: str, client_secret: str, redirect_uri: str, *, transport: Transport = requests_transport) -> None:
        self.client_id, self._secret, self.redirect_uri, self._t = client_id, _Secret(client_secret), redirect_uri, transport

    def authorize_url(self) -> tuple[str, str]:
        state = secrets.token_urlsafe(24)
        q = urllib.parse.urlencode({"response_type": "code", "client_id": self.client_id, "redirect_uri": self.redirect_uri, "state": state})
        return f"{FIKEN_AUTHORIZE}?{q}", state

    def exchange_code(self, code: str, state: str, expected_state: str) -> "_Secret":
        """Kept for the original signature; the connection service uses ``connections.OAuthClient`` which also returns the refresh token."""
        if not secrets.compare_digest(state, expected_state):
            raise ConnectorError("OAuth state mismatch")
        _check("POST", FIKEN_TOKEN, handshake=True)
        auth = base64.b64encode(f"{self.client_id}:{self._secret.get()}".encode()).decode()
        status, body = self._t("POST", FIKEN_TOKEN, {"Authorization": f"Basic {auth}", "Accept": "application/json"}, None,
                               {"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri})
        _status(status)
        token = (body or {}).get("access_token")
        if not token:
            raise ConnectorError("provider did not return an access token")
        return _Secret(token, ttl=float((body or {}).get("expires_in") or 3000))


def fiken_companies(access_token: str, *, transport: Transport = requests_transport) -> list[dict]:
    """GET /companies for the signed-in Fiken user. Only companies on the test-company allow-list are returned (see BIAP_FIKEN_TEST_COMPANY_SLUGS)."""
    url = f"{FIKEN_API}/companies"
    _check("GET", url)
    status, body = transport("GET", url, {"Authorization": f"Bearer {_Secret(access_token).get()}", "Accept": "application/json"}, {"pageSize": 100}, None)
    _status(status)
    allowed = allowed_fiken_slugs()
    return [{"id": str(c["slug"]), "name": c.get("name") or "", "orgNumber": c.get("organizationNumber") or None}
            for c in (body or []) if isinstance(c, dict) and c.get("slug") and str(c["slug"]) in allowed]


class FikenReader:
    provider = "fiken"

    def __init__(self, access_token: "_Secret | str", company_slug: str, *, transport: Transport = requests_transport) -> None:
        if company_slug not in allowed_fiken_slugs():
            raise ConnectorError("this Fiken company is not on the test-company allow-list (BIAP_FIKEN_TEST_COMPANY_SLUGS)")
        self._token = access_token if isinstance(access_token, _Secret) else _Secret(access_token)
        self.slug, self._t = company_slug, transport

    def _get(self, path: str, params: Optional[dict] = None) -> Any:
        url = f"{FIKEN_API}{path}"
        _check("GET", url)
        status, body = self._t("GET", url, {"Authorization": f"Bearer {self._token.get()}", "Accept": "application/json"}, params, None)
        _status(status)
        return body

    def accounts(self, on: str) -> list[dict]:
        rows = self._get(f"/companies/{self.slug}/accounts", {"date": on, "pageSize": 100}) or []
        return [{"code": str(r["accountCode"]), "name": r.get("name", "")} for r in rows if isinstance(r, dict) and r.get("accountCode")]

    def balances(self, on: str) -> list[dict]:
        rows = self._get(f"/companies/{self.slug}/accountBalances", {"date": on, "pageSize": 100}) or []
        return [{"code": str(r["accountCode"]), "name": r.get("name", ""), "balance": float(r["balance"]) / 100.0}
                for r in rows if isinstance(r, dict) and r.get("accountCode") and r.get("balance") is not None]      # Fiken amounts are in minor units (cents/øre)


# ---------------------------------------------------------------- Fortnox and e-conomic (read-only, mock-tested; field names to be verified on a real account)
class FortnoxReader:
    provider = "fortnox"

    def __init__(self, access_token: "_Secret | str", *, transport: Transport = requests_transport) -> None:
        self._token = access_token if isinstance(access_token, _Secret) else _Secret(access_token)
        self._t = transport

    def _get(self, path: str, params: Optional[dict] = None) -> Any:
        url = f"{FORTNOX_API}{path}"
        _check("GET", url)
        status, body = self._t("GET", url, {"Authorization": f"Bearer {self._token.get()}", "Accept": "application/json"}, params, None)
        _status(status)
        return body

    def company(self) -> dict:
        info = (self._get("/companyinformation") or {}).get("CompanyInformation") or {}
        return {"name": info.get("CompanyName", ""), "currency": "SEK"}

    def companies(self) -> list[dict]:
        info = (self._get("/companyinformation") or {}).get("CompanyInformation") or {}
        org = info.get("OrganizationNumber") or None
        cid = info.get("DatabaseNumber") or org
        return [{"id": str(cid), "name": info.get("CompanyName", ""), "orgNumber": org}] if cid else []

    def financial_years(self) -> list[dict]:
        rows = (self._get("/financialyears") or {}).get("FinancialYears") or []
        return [{"id": r.get("Id"), "from": r.get("FromDate"), "to": r.get("ToDate")} for r in rows if r.get("Id") is not None]

    def balances(self, financial_year_id: int) -> list[dict]:
        rows = (self._get("/accounts", {"financialyear": financial_year_id}) or {}).get("Accounts") or []
        out = []
        for r in rows:
            bal = r.get("BalanceCarriedForward")
            if r.get("Number") is not None and bal is not None:
                out.append({"code": str(r["Number"]), "name": r.get("Description", ""), "balance": float(bal)})
        return out


class EconomicReader:
    """e-conomic has no OAuth: an app secret token (ours, from the environment) plus the customer's agreement grant token."""
    provider = "e-conomic"

    def __init__(self, app_secret: str, grant_token: str, *, transport: Transport = requests_transport) -> None:
        self._app, self._grant, self._t = _Secret(app_secret), _Secret(grant_token), transport

    def _get(self, path: str, params: Optional[dict] = None) -> Any:
        url = f"{ECONOMIC_API}{path}"
        _check("GET", url)
        headers = {"X-AppSecretToken": self._app.get(), "X-AgreementGrantToken": self._grant.get(), "Accept": "application/json"}
        status, body = self._t("GET", url, headers, params, None)
        _status(status)
        return body

    def company(self) -> dict:
        body = self._get("/self") or {}
        return {"name": body.get("companyName") or (body.get("company") or {}).get("name", ""), "currency": body.get("baseCurrency", "DKK")}

    def companies(self) -> list[dict]:
        body = self._get("/self") or {}
        aid = body.get("agreementNumber")
        if aid is None:
            return []
        return [{"id": str(aid), "name": body.get("companyName") or (body.get("company") or {}).get("name", ""), "orgNumber": (body.get("company") or {}).get("vatNumber") or None}]

    def balances(self) -> list[dict]:
        rows = (self._get("/accounts", {"pagesize": 1000}) or {}).get("collection") or []
        return [{"code": str(r["accountNumber"]), "name": r.get("name", ""), "balance": float(r["balance"])}
                for r in rows if r.get("accountNumber") is not None and r.get("balance") is not None]


# ---------------------------------------------------------------- balances -> SMB `risk` proposal (Norwegian standard chart NS 4102 ranges)
def risk_proposal(balances: list[dict], *, period: str, currency: str = "NOK") -> dict:
    """Group account balances by NS 4102 ranges into the balance-sheet lines the `risk` module needs. It is a PROPOSAL: the user reviews and confirms it
    (same path as a PDF). Revenue and EBIT need the income statement, which this proposal does not read; they stay missing."""
    def total(lo: int, hi: int) -> float:
        return sum(b["balance"] for b in balances if b["code"].isdigit() and lo <= int(b["code"][:4]) <= hi)
    current_assets = total(1400, 1999)
    fixed_assets = total(1000, 1399)
    equity = -total(2000, 2099)                                      # liabilities and equity carry credit (negative) balances in most ledgers
    long_term = -total(2100, 2299)
    current_liab = -total(2300, 2999)
    prop = {"period": period, "currency": currency, "current_assets": current_assets, "current_liabilities": current_liab,
            "total_assets": current_assets + fixed_assets, "total_equity": equity, "total_liabilities": long_term + current_liab}
    return {"module": "risk", "fields": prop, "stillMissing": ["retained_earnings", "operating_income"], "confirmationRequired": True,
            "note": "Balance-sheet grouping by NS 4102 account ranges (1000-1399 fixed, 1400-1999 current assets, 2000-2099 equity, 2100-2299 long-term, 2300-2999 current liabilities). "
                    "Check against the company's own statement; retained earnings and operating profit come from the equity note and the income statement."}


def _sum(balances: list[dict], lo: int, hi: int) -> float:
    return sum(b["balance"] for b in balances if b["code"].isdigit() and lo <= int(b["code"][:4]) <= hi)


def income_proposal(balances: list[dict], *, period: str, currency: str) -> dict:
    """Revenue (3000-3999, credit balances) and operating costs (4000-7999) from result accounts: the same ranges in NS 4102 and the Swedish BAS chart."""
    revenue, costs = -_sum(balances, 3000, 3999), _sum(balances, 4000, 7999)
    return {"revenue": revenue, "costs": costs, "operating_income": revenue - costs}


def kpi_proposal(balances: list[dict], *, period: str, currency: str) -> dict:
    inc = income_proposal(balances, period=period, currency=currency)
    return {"module": "kpi", "fields": {"period": period, "currency": currency, "revenue": inc["revenue"], "costs": inc["costs"]},
            "stillMissing": [], "confirmationRequired": True,
            "note": "Revenue = accounts 3000-3999, costs = 4000-7999 (Norwegian NS 4102 and Swedish BAS ranges). Check against the company's own income statement before confirming."}


def risk_proposal_full(balances: list[dict], *, period: str, currency: str, chart: str = "NS4102") -> dict:
    """Balance sheet plus the income-statement lines the Altman Z'' needs. ``chart``: NS4102 (Tripletex, Fiken) or BAS (Fortnox). Still a proposal."""
    base = risk_proposal(balances, period=period, currency=currency)
    fields = dict(base["fields"])
    inc = income_proposal(balances, period=period, currency=currency)
    if any(3000 <= int(b["code"][:4]) <= 7999 for b in balances if b["code"].isdigit()):
        fields["revenue"], fields["operating_income"] = inc["revenue"], inc["operating_income"]
    lo, hi = (2090, 2099) if chart == "BAS" else (2050, 2099)
    re_ = -_sum(balances, lo, hi)
    if re_:
        fields["retained_earnings"] = re_
    missing = [k for k in ("retained_earnings", "operating_income") if k not in fields]
    base.update({"fields": fields, "stillMissing": missing})
    base["note"] += f" Retained earnings are read from accounts {lo}-{hi}; operating income = revenue (3xxx) minus costs (4xxx-7xxx)."
    return base
