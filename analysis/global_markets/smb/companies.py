"""Several independent company profiles per user.

Isolation is structural, not a filter: every company has its OWN encrypted file and its OWN derived key, because the store is addressed by a
*scope key* instead of the bare user id. The first ("main") company keeps the bare user id, so everything saved before companies existed stays
exactly where it was. Other companies use ``<user>:c:<id>``. The demo company is just one more company (id ``demo``, flag ``demo``), which is
what keeps demo and real data apart: nothing is ever copied between companies, and resetting the demo deletes only the demo company's file.

The list of a user's companies (names, ids, flags; no figures) lives in the user's own base file under ``companies``.
"""
from __future__ import annotations

import re
import uuid
from typing import Optional

from .store import CustomerStore, _now

MAIN = "main"
DEMO = "demo"
MAX_COMPANIES = 20
_ID = re.compile(r"^(main|demo|c[0-9a-f]{8})$")


class CompanyError(ValueError):
    """Bad company request (unknown id, limit reached, demo misuse)."""


def valid_id(company_id: str) -> bool:
    return isinstance(company_id, str) and bool(_ID.fullmatch(company_id))


def scope_key(user_id: str, company_id: Optional[str]) -> str:
    """Storage address for a company. ``main`` is the bare user id (backward compatible)."""
    if not company_id or company_id == MAIN:
        return user_id
    if not valid_id(company_id):
        raise CompanyError("unknown company")
    return f"{user_id}:c:{company_id}"


def _index(store: CustomerStore, user_id: str) -> dict:
    data = store.load(user_id)
    return {"companies": list(data.get("companies") or []), "active": data.get("activeCompany") or MAIN}


def _main_entry(store: CustomerStore, user_id: str, idx: dict) -> dict:
    prof = store.get_profile(user_id)
    meta = next((c for c in idx["companies"] if c.get("id") == MAIN), {})
    return {"id": MAIN, "name": prof.get("companyName") or meta.get("name") or "My company", "industry": prof.get("industry") or meta.get("industry"),
            "country": prof.get("country") or meta.get("country"), "currency": prof.get("currency"), "demo": False, "createdAt": meta.get("createdAt")}


def list_companies(store: CustomerStore, user_id: str) -> dict:
    idx = _index(store, user_id)
    out = [_main_entry(store, user_id, idx)] + [c for c in idx["companies"] if c.get("id") != MAIN]
    active = idx["active"] if any(c["id"] == idx["active"] for c in out) else MAIN
    return {"companies": out, "active": active, "max": MAX_COMPANIES}


def get_company(store: CustomerStore, user_id: str, company_id: str) -> dict:
    found = next((c for c in list_companies(store, user_id)["companies"] if c["id"] == company_id), None)
    if not found:
        raise CompanyError("unknown company")
    return found


def resolve(store: CustomerStore, user_id: str, company_id: Optional[str]) -> str:
    """Scope key for the requested company (header), else the stored active one, else main. Unknown ids are refused, never mapped to main."""
    if company_id in (None, ""):
        company_id = list_companies(store, user_id)["active"]
    if company_id == MAIN:
        return user_id
    if not valid_id(company_id) or not any(c["id"] == company_id for c in list_companies(store, user_id)["companies"]):
        raise CompanyError("unknown company")
    return scope_key(user_id, company_id)


def _save_index(store: CustomerStore, user_id: str, mutate) -> dict:
    lock = store._locked(user_id)
    try:
        data = store.load(user_id)
        mutate(data)
        store._write(user_id, data)
        return data
    finally:
        lock.close()


def create_company(store: CustomerStore, user_id: str, *, name: str, currency: str, industry: Optional[str] = None, country: Optional[str] = None,
                   demo: bool = False) -> dict:
    name = (name or "").strip()
    if not name or len(name) > 120:
        raise CompanyError("a company name (1-120 characters) is required")
    cur = list_companies(store, user_id)["companies"]
    if len(cur) >= MAX_COMPANIES:
        raise CompanyError(f"at most {MAX_COMPANIES} companies per account")
    if demo and any(c["id"] == DEMO for c in cur):
        raise CompanyError("the demo company already exists")
    cid = DEMO if demo else "c" + uuid.uuid4().hex[:8]
    entry = {"id": cid, "name": name, "industry": industry or None, "country": country or None, "currency": currency, "demo": bool(demo), "createdAt": _now()}
    key = scope_key(user_id, cid)
    store.put_profile(key, {k: v for k, v in {"companyName": name, "currency": currency, "industry": industry, "country": country}.items() if v})
    _save_index(store, user_id, lambda d: d.setdefault("companies", []).append(entry))
    return entry


def update_company(store: CustomerStore, user_id: str, company_id: str, **fields) -> dict:
    get_company(store, user_id, company_id)
    allowed = {k: v for k, v in fields.items() if k in ("name", "industry", "country", "currency") and v is not None}

    def mut(d):
        lst = d.setdefault("companies", [])
        e = next((c for c in lst if c.get("id") == company_id), None)
        if e is None:                                   # the implicit main company gets an index row the first time it is edited
            e = {"id": MAIN, "demo": False, "createdAt": _now()}
            lst.append(e)
        e.update(allowed)
    _save_index(store, user_id, mut)
    return get_company(store, user_id, company_id)


def set_active(store: CustomerStore, user_id: str, company_id: str) -> str:
    get_company(store, user_id, company_id)
    _save_index(store, user_id, lambda d: d.__setitem__("activeCompany", company_id))
    return company_id


def delete_company(store: CustomerStore, user_id: str, company_id: str) -> bool:
    """Deletes one NON-main company (its file, its key-bound data and its index row). Only on the owner's explicit request. Other companies are untouched."""
    if company_id == MAIN:
        raise CompanyError("the main company cannot be deleted; delete its datasets instead")
    get_company(store, user_id, company_id)
    key = scope_key(user_id, company_id)
    path = store.path_for(key)
    for p in (path, path.with_name(path.name + ".bak")):
        p.unlink(missing_ok=True)
    _save_index(store, user_id, lambda d: (d.__setitem__("companies", [c for c in d.get("companies", []) if c.get("id") != company_id]),
                                           d.__setitem__("activeCompany", MAIN) if d.get("activeCompany") == company_id else None))
    return True


def split_scope(scope: str) -> tuple:
    """Inverse of scope_key: ``(user_id, company_id)``. A bare id is the main company."""
    head, sep, tail = scope.rpartition(":c:")
    if sep and head and valid_id(tail) and tail not in (MAIN,):
        return head, tail
    return scope, MAIN


def is_demo_scope(scope: str) -> bool:
    """True when ``scope`` addresses the demo company's data."""
    return split_scope(scope)[1] == DEMO


def sync_from_profile(store: CustomerStore, scope: str, profile: dict) -> None:
    """Keeps the company index entry (name, industry, country, currency) in step with the saved profile. Best effort."""
    user, cid = split_scope(scope)
    fields = {"name": profile.get("companyName"), "industry": profile.get("industry"), "country": profile.get("country"), "currency": profile.get("currency")}
    try:
        update_company(store, user, cid, **{k: v for k, v in fields.items() if v})
    except CompanyError:
        pass
