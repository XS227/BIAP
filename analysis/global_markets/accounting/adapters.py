"""Provider-neutral adapter interface for accounting systems + the capability matrix. ONLY the sandbox adapter is implemented.

Scopes are separate: ``read`` (inspect), ``draft`` (create a draft voucher), ``submit`` (post/approve in the provider) - this module's
interface has no submit call at all: BIAP never posts or pays. Credentials are never stored here (OAuth is a later phase)."""
from __future__ import annotations

import abc
import uuid
from typing import Any, Mapping

READ, DRAFT = "read", "draft"


class Transient(Exception):
    """Temporary provider failure (timeout, 429, 5xx): the caller may retry with the same idempotency key."""


class Adapter(abc.ABC):
    name = "abstract"
    Transient = Transient

    @abc.abstractmethod
    def capabilities(self) -> dict: ...

    @abc.abstractmethod
    def list_accounts(self) -> list[dict]: ...

    @abc.abstractmethod
    def create_draft(self, entry: Mapping[str, Any], *, idempotency_key: str) -> dict: ...


class SandboxAdapter(Adapter):
    """In-memory mock provider for tests and demos. Deterministic; supports injected transient failures; deduplicates on the idempotency key."""
    name = "sandbox"

    def __init__(self, chart: Mapping[str, Any] | None = None, fail_next: int = 0):
        self.chart, self.fail_next, self.drafts, self.calls = chart or {}, fail_next, {}, 0

    def capabilities(self) -> dict:
        return {"read": True, "createDraft": True, "post": False, "pay": False, "live": False}

    def list_accounts(self) -> list[dict]:
        return [{"code": c, "name": a["name"]} for c, a in (self.chart.get("accounts") or {}).items()]

    def create_draft(self, entry, *, idempotency_key):
        self.calls += 1
        if self.fail_next > 0:
            self.fail_next -= 1
            raise Transient("sandbox: simulated 503")
        if idempotency_key in self.drafts:
            return self.drafts[idempotency_key]
        if entry.get("status") != "approved":
            raise ValueError("sandbox accepts approved entries only")
        d = {"draftId": "sbx_" + uuid.uuid4().hex[:10], "state": "draft"}
        self.drafts[idempotency_key] = d
        return d


# Honest status per provider (issue #141 order). 'implemented' means working code in this repository, not 'available to customers'.
MATRIX = [
    {"provider": "sandbox", "status": "implemented (mock)", "auth": "none", "read": True, "createDraft": True, "post": False, "live": False, "note": "tests and demo only"},
    {"provider": "tripletex", "status": "read-only client written (readers.py, mock-tested, test environment only, not run against a real sandbox)", "auth": "consumer + employee token (session)", "read": "mock-tested", "createDraft": "planned (voucher without posting is not confirmed: verify in the API)", "post": False, "live": False, "note": "first-pilot candidate; needs API access"},
    {"provider": "fiken", "status": "read-only client written (readers.py, mock-tested, allow-listed test companies only, not run against a real sandbox)", "auth": "OAuth 2.0", "read": "mock-tested", "createDraft": "planned (draft purchases/journal drafts: verify in the API)", "post": False, "live": False, "note": "first-pilot candidate; needs API access"},
    {"provider": "poweroffice-go", "status": "not implemented", "auth": "OAuth 2.0 client credentials", "read": "planned", "createDraft": "unverified", "post": False, "live": False, "note": ""},
    {"provider": "visma", "status": "not implemented", "auth": "product-specific (eAccounting, Net, Business NXT)", "read": "planned", "createDraft": "unverified", "post": False, "live": False, "note": "each Visma product is a separate adapter"},
    {"provider": "fortnox", "status": "not implemented", "auth": "OAuth 2.0", "read": "planned", "createDraft": "unverified", "post": False, "live": False, "note": ""},
    {"provider": "e-conomic", "status": "not implemented", "auth": "app + agreement grant token", "read": "planned", "createDraft": "unverified", "post": False, "live": False, "note": ""},
    {"provider": "xero", "status": "not implemented", "auth": "OAuth 2.0", "read": "planned", "createDraft": "planned (manual journals / bills in DRAFT status: verify in the API)", "post": False, "live": False, "note": ""},
    {"provider": "quickbooks", "status": "not implemented", "auth": "OAuth 2.0", "read": "planned", "createDraft": "unverified (QuickBooks has no draft state for most objects)", "post": False, "live": False, "note": "may need 'stop and explain'"},
    {"provider": "dynamics365", "status": "not implemented", "auth": "Microsoft Entra ID (OAuth 2.0)", "read": "planned", "createDraft": "unverified", "post": False, "live": False, "note": ""},
    {"provider": "sap", "status": "not implemented", "auth": "customer-specific", "read": False, "createDraft": False, "post": False, "live": False, "note": "S/4HANA, Business One and ECC are separate adapters with customer-specific permissions"},
]


def get_adapter(name: str, chart: Mapping[str, Any] | None = None) -> Adapter:
    if name == "sandbox":
        return SandboxAdapter(chart)
    raise KeyError(f"provider '{name}' is not implemented")
