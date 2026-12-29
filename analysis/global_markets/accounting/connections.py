"""Connections to a customer's own accounting system: OAuth 2.0 authorization-code flow with state, encrypted token storage, refresh, disconnect, and READ-ONLY import.

* Credentials of OUR app (client id/secret, consumer/app tokens, redirect URI) come only from environment variables on the server; this module never
  reads a file and never prints, logs or returns a value. Missing variables mean "not configured", nothing else.
* The customer's tokens are stored only in that customer's encrypted file (``smb.store.CustomerStore.put_connection``). The status call returns no token.
* Providers: fiken and fortnox (OAuth 2.0), e-conomic (app secret + agreement grant token, no OAuth), tripletex (consumer token from env + the
  customer's employee token; Tripletex has no OAuth). All four are read-only (GET only, see ``readers``); nothing is posted or paid.
* STATUS: tested with mocks only. Endpoint paths, scope names and field names were taken from the providers' public documentation and web
  summaries and are listed in the report as "to verify" before the first real connection.
"""
from __future__ import annotations

import base64
import os
import time
import urllib.parse
from typing import Any, Callable, Optional

from . import readers
from .readers import AuthRefused, ConnectorError, NotConnected, Transient, Transport, _Secret, _check, _status, requests_transport

REFRESH_MARGIN = 120          # seconds before expiry at which a token is refreshed

PROVIDERS: dict[str, dict] = {
    "fiken": {"label": "Fiken", "kind": "oauth2", "country": "NO", "env": ("BIAP_FIKEN_CLIENT_ID", "BIAP_FIKEN_CLIENT_SECRET", "BIAP_FIKEN_REDIRECT_URI"),
              "authorize": readers.FIKEN_AUTHORIZE, "token": readers.FIKEN_TOKEN, "scope": "", "basic_auth": True},
    "fortnox": {"label": "Fortnox", "kind": "oauth2", "country": "SE", "env": ("BIAP_FORTNOX_CLIENT_ID", "BIAP_FORTNOX_CLIENT_SECRET", "BIAP_FORTNOX_REDIRECT_URI"),
                "authorize": "https://apps.fortnox.se/oauth-v1/auth", "token": "https://apps.fortnox.se/oauth-v1/token", "scope_env": "BIAP_FORTNOX_SCOPES",
                "scope": "companyinformation bookkeeping", "basic_auth": True, "extra": {"access_type": "offline"}},
    "e-conomic": {"label": "e-conomic", "kind": "grant", "country": "DK", "env": ("BIAP_ECONOMIC_APP_SECRET_TOKEN", "BIAP_ECONOMIC_APP_PUBLIC_TOKEN", "BIAP_ECONOMIC_REDIRECT_URI"),
                  "authorize": "https://secure.e-conomic.com/secure/api1/requestaccess.aspx"},
    "tripletex": {"label": "Tripletex", "kind": "token", "country": "NO", "env": ("BIAP_TRIPLETEX_CONSUMER_TOKEN",)},
}
ORDER = ("tripletex", "fiken", "fortnox", "e-conomic")

# Systems BIAP can list but has NOT built a connector for. They are status rows only (not in PROVIDERS): no start/import endpoint exists for them, they are
# always "Not connected", and nothing is simulated. No endpoint or API detail is invented.
UNVERIFIED: tuple = (
    {"provider": "visma", "label": "Visma", "country": "NO/SE", "note": "Not connected: no verified API integration for Visma products in this build (e-conomic, above, is the only Visma-family connector with code)."},
    {"provider": "other", "label": "Other accounting systems", "country": None, "note": "Not connected: no connector built. Export a CSV or Excel file from your system and import it instead."},
    {"provider": "sipress", "label": "SIpress API", "country": None, "note": "Not connected: no verified public API documentation; not built."},
)

# Factual, short notes on test access. Where BIAP has not verified something it says so; no URL is invented.
SANDBOX: dict[str, dict] = {
    "fiken": {"available": True, "note": "Fiken lets an account create a test company. BIAP only reads companies listed in BIAP_FIKEN_TEST_COMPANY_SLUGS. App credentials need Fiken approval."},
    "tripletex": {"available": True, "note": "Tripletex offers a separate test API host, which is the only host BIAP uses (production is refused). The consumer token needs Tripletex approval; no OAuth."},
    "e-conomic": {"available": True, "note": "e-conomic issues demo agreement grant tokens for developers. The app tokens need credentials from e-conomic (needs provider approval)."},
    "fortnox": {"available": True, "note": "Fortnox has developer/test tenants through its developer portal. Needs a developer account and client credentials; BIAP has not verified a tenant (needs provider approval/credentials)."},
}


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def configured(provider: str) -> bool:
    return provider in PROVIDERS and all(_env(v) for v in PROVIDERS[provider]["env"])


def missing_env(provider: str) -> list[str]:
    """Names only, never values."""
    return [v for v in PROVIDERS[provider]["env"] if not _env(v)]


def callback_path(provider: str) -> str:
    return f"/global/smb/connections/{provider}/callback"


class ConnectionService:
    def __init__(self, store, *, transport: Transport = requests_transport, now: Callable[[], float] = time.time) -> None:
        self.store, self._t, self._now = store, transport, now

    # ------------------------------------------------------------------ status
    def status(self, user: str) -> list[dict]:
        saved = self.store.list_connections(user)
        out = []
        for p in ORDER:
            cfg = PROVIDERS[p]
            rec = saved.get(p)
            out.append({"provider": p, "label": cfg["label"], "kind": cfg["kind"], "country": cfg["country"], "configured": configured(p),
                        "connected": bool(rec) and not rec.get("needsReconnect"), "needsReconnect": bool(rec and rec.get("needsReconnect")),
                        "connectedAt": (rec or {}).get("connectedAt"), "expiresAt": (rec or {}).get("expiresAt"), "readOnly": True,
                        "lastSyncAt": (rec or {}).get("lastSyncAt"), "company": (rec or {}).get("company"),
                        "sandbox": dict(SANDBOX[p]), "credentialsMissing": missing_env(p)})
        return out

    @staticmethod
    def unverified_status() -> list[dict]:
        """Rows for systems with no connector in this build. Always "Not connected"; there is no start/import endpoint behind them."""
        return [{"provider": u["provider"], "label": u["label"], "country": u["country"], "connected": False, "configured": False, "available": False,
                 "status": "Not connected", "note": u["note"], "readOnly": True} for u in UNVERIFIED]

    # ------------------------------------------------------------------ connect
    def start(self, user: str, provider: str, *, employee_token: Optional[str] = None) -> dict:
        cfg = self._cfg(provider)
        if not configured(provider):
            raise ConnectorError("this connection is not set up on the server yet")
        if cfg["kind"] == "token":                                  # Tripletex: no browser step
            if not employee_token or len(employee_token) > 300:
                raise ConnectorError("an employee token is required")
            reader = readers.TripletexReader(_env("BIAP_TRIPLETEX_CONSUMER_TOKEN"), employee_token, transport=self._t)
            reader.open_session()                                   # proves the tokens work before anything is stored
            self.store.put_connection(user, provider, {"employeeToken": employee_token, "connectedAt": self._iso(), "scope": "read"})
            return {"connected": True}
        state = self.store.new_state(user, provider)
        if cfg["kind"] == "grant":
            redirect = f"{_env('BIAP_ECONOMIC_REDIRECT_URI')}?{urllib.parse.urlencode({'state': state})}"
            q = urllib.parse.urlencode({"appPublicToken": _env("BIAP_ECONOMIC_APP_PUBLIC_TOKEN"), "redirectUrl": redirect})
            return {"authorizeUrl": f"{cfg['authorize']}?{q}"}
        scope = _env(cfg.get("scope_env", "")) or cfg.get("scope", "")
        params = {"response_type": "code", "client_id": _env(cfg["env"][0]), "redirect_uri": _env(cfg["env"][2]), "state": state, **cfg.get("extra", {})}
        if scope:
            params["scope"] = scope
        return {"authorizeUrl": f"{cfg['authorize']}?{urllib.parse.urlencode(params)}"}

    def callback(self, provider: str, params: dict) -> str:
        """Called by the provider's redirect (no login header): the single-use state identifies the user. -> user id. Raises ConnectorError."""
        cfg = self._cfg(provider)
        if params.get("error"):
            self.store.pop_state(params.get("state", ""), provider)
            raise ConnectorError("the provider reported that access was not granted")
        user = self.store.pop_state(params.get("state", ""), provider)
        if not user:
            raise ConnectorError("unknown, expired or already used state: start the connection again")
        if cfg["kind"] == "grant":
            grant = params.get("token") or ""
            if not grant or len(grant) > 300:
                raise ConnectorError("the provider did not return an access token")
            readers.EconomicReader(_env("BIAP_ECONOMIC_APP_SECRET_TOKEN"), grant, transport=self._t).company()      # GET /self proves both tokens
            self.store.put_connection(user, provider, {"grantToken": grant, "connectedAt": self._iso(), "scope": "read"})
            return user
        code = params.get("code") or ""
        if not code or len(code) > 2000:
            raise ConnectorError("the provider did not return an authorization code")
        tok = self._token_request(provider, {"grant_type": "authorization_code", "code": code, "redirect_uri": _env(cfg["env"][2])})
        self.store.put_connection(user, provider, {**tok, "connectedAt": self._iso()})
        return user

    # ------------------------------------------------------------------ tokens
    def _token_request(self, provider: str, form: dict) -> dict:
        cfg = PROVIDERS[provider]
        url = cfg["token"]
        _check("POST", url, handshake=True)
        auth = base64.b64encode(f"{_env(cfg['env'][0])}:{_env(cfg['env'][1])}".encode()).decode()
        status, body = self._t("POST", url, {"Authorization": f"Basic {auth}", "Accept": "application/json"}, None, form)
        if status in (400, 401):
            raise AuthRefused("the provider refused the code or refresh token: connect again")
        _status(status)
        body = body or {}
        if not body.get("access_token"):
            raise ConnectorError("provider did not return an access token")
        return {"access": body["access_token"], "refresh": body.get("refresh_token"), "expiresAt": self._now() + float(body.get("expires_in") or 3000),
                "scope": body.get("scope", cfg.get("scope", ""))}

    def access_token(self, user: str, provider: str) -> str:
        """A valid access token, refreshed (and the rotated refresh token saved) when it is about to expire."""
        cfg = self._cfg(provider)
        rec = self.store.get_connection(user, provider)
        if not rec or rec.get("needsReconnect"):
            raise (AuthRefused if rec else NotConnected)("not connected: connect your accounting system first")
        if cfg["kind"] != "oauth2":
            raise ConnectorError("this provider has no OAuth token")
        if float(rec.get("expiresAt", 0)) - self._now() > REFRESH_MARGIN:
            return rec["access"]
        if not rec.get("refresh"):
            self.store.put_connection(user, provider, {**rec, "needsReconnect": True})
            raise AuthRefused("the access has expired: connect again")
        try:
            tok = self._token_request(provider, {"grant_type": "refresh_token", "refresh_token": rec["refresh"]})
        except Transient:
            raise                                                   # a provider outage is not a reason to drop the connection
        except ConnectorError:
            self.store.put_connection(user, provider, {**rec, "needsReconnect": True})
            raise
        self.store.put_connection(user, provider, {**rec, **{k: v for k, v in tok.items() if v is not None}, "refresh": tok.get("refresh") or rec["refresh"], "needsReconnect": False})
        return tok["access"]

    def disconnect(self, user: str, provider: str) -> bool:
        """Deletes our stored tokens. The provider keeps its own record of the app grant: the customer can also remove it in the accounting system's settings."""
        self._cfg(provider)
        return self.store.delete_connection(user, provider)

    # ------------------------------------------------------------------ import (read only) -> proposals that the user must confirm
    def import_proposal(self, user: str, provider: str, module: str, *, period: Optional[str] = None, company: Optional[str] = None) -> dict:
        """Read-only proposal for the selected company. Records ``lastSyncAt`` once a proposal exists; nothing is saved as a dataset."""
        out = self._reconnect_on_refusal(user, provider, lambda: self._import(user, provider, module, period=period, company=company))
        rec = self.store.get_connection(user, provider)
        if rec:
            self.store.put_connection(user, provider, {**rec, "lastSyncAt": self._iso()})
        return out

    sync = import_proposal

    def _reconnect_on_refusal(self, user: str, provider: str, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except AuthRefused:
            rec = self.store.get_connection(user, provider)
            if rec and not rec.get("needsReconnect"):
                self.store.put_connection(user, provider, {**rec, "needsReconnect": True})
            raise

    def _reader(self, user: str, provider: str, rec: dict):
        if provider == "tripletex":
            r = readers.TripletexReader(_env("BIAP_TRIPLETEX_CONSUMER_TOKEN"), rec["employeeToken"], transport=self._t)
            r.open_session()
            return r
        if provider == "fortnox":
            return readers.FortnoxReader(self.access_token(user, provider), transport=self._t)
        return readers.EconomicReader(_env("BIAP_ECONOMIC_APP_SECRET_TOKEN"), rec["grantToken"], transport=self._t)

    def _connected(self, user: str, provider: str) -> dict:
        rec = self.store.get_connection(user, provider)
        if not rec:
            raise NotConnected("not connected: connect your accounting system first")
        if rec.get("needsReconnect"):
            raise AuthRefused("not connected: the access expired or was refused, connect again")
        return rec

    def companies(self, user: str, provider: str) -> list[dict]:
        """Companies the customer's login can read (read only): [{id, name, orgNumber|None}]."""
        self._cfg(provider)
        rec = self._connected(user, provider)

        def go() -> list[dict]:
            if provider == "fiken":
                return readers.fiken_companies(self.access_token(user, provider), transport=self._t)
            return self._reader(user, provider, rec).companies()
        return self._reconnect_on_refusal(user, provider, go)

    def select_company(self, user: str, provider: str, company_id: str) -> dict:
        self._cfg(provider)
        if not company_id or len(company_id) > 100:
            raise ConnectorError("company is required")
        if provider == "fiken" and company_id not in readers.allowed_fiken_slugs():
            raise ConnectorError("this Fiken company is not on the test-company allow-list (BIAP_FIKEN_TEST_COMPANY_SLUGS)")
        match = next((c for c in self.companies(user, provider) if c["id"] == company_id), None)
        if not match:
            raise ConnectorError("this company is not available to the connected login")
        rec = self.store.get_connection(user, provider) or {}
        chosen = {"id": match["id"], "name": match["name"]}
        self.store.put_connection(user, provider, {**rec, "company": chosen})
        return chosen

    def _import(self, user: str, provider: str, module: str, *, period: Optional[str] = None, company: Optional[str] = None) -> dict:
        if module not in ("risk", "kpi"):
            raise ConnectorError("accounting import supports the risk and kpi modules")
        cfg = self._cfg(provider)
        rec = self._connected(user, provider)
        company = company or (rec.get("company") or {}).get("id")
        year = (period or str(int(time.strftime("%Y", time.gmtime(self._now()))) - 1))
        if not (year.isdigit() and len(year) == 4):
            raise ConnectorError("period must be a year such as 2025")
        if provider == "tripletex":
            r = readers.TripletexReader(_env("BIAP_TRIPLETEX_CONSUMER_TOKEN"), rec["employeeToken"], transport=self._t)
            r.open_session()
            balances, currency, chart = r.balances(f"{year}-01-01", f"{year}-12-31"), "NOK", "NS4102"
        elif provider == "fiken":
            r = readers.FikenReader(self.access_token(user, provider), company or "", transport=self._t)
            balances, currency, chart = r.balances(f"{year}-12-31"), "NOK", "NS4102"
        elif provider == "fortnox":
            r = readers.FortnoxReader(self.access_token(user, provider), transport=self._t)
            fy = next((y for y in r.financial_years() if str(y.get("to", ""))[:4] == year), None)
            if not fy:
                raise ConnectorError(f"no financial year ending in {year}")
            balances, currency, chart = r.balances(fy["id"]), "SEK", "BAS"
        else:
            r = readers.EconomicReader(_env("BIAP_ECONOMIC_APP_SECRET_TOKEN"), rec["grantToken"], transport=self._t)
            return {"module": module, "fields": {"period": year, "currency": "DKK"}, "stillMissing": ["all balance-sheet and income figures"], "confirmationRequired": True,
                    "balancesRead": len(r.balances()), "note": "e-conomic charts of accounts are set up per company, so no automatic mapping is made. Enter or upload the figures; the connection only proves access."}
        if not balances:
            raise ConnectorError("the accounting system returned no balances for this period")
        prop = readers.kpi_proposal(balances, period=year, currency=currency) if module == "kpi" else readers.risk_proposal_full(balances, period=year, currency=currency, chart=chart)
        return {**prop, "provider": provider, "accountsRead": len(balances)}

    # ------------------------------------------------------------------ helpers
    def _cfg(self, provider: str) -> dict:
        if provider not in PROVIDERS:
            raise ConnectorError("unknown provider")
        return PROVIDERS[provider]

    def _iso(self) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self._now()))
