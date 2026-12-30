"""SMB module routes: a small unlisted company enters its own data and the modules calculate on it. Flag ``SMB_MODULES_ENABLED`` (default off -> 404).

Every route needs a user token; the user id is the tenant (one encrypted file per customer). Uploaded files are processed in memory and not kept; only the
validated rows the user saved are stored (encrypted). A PDF is only ever *extracted for review*: nothing is stored or calculated from it until the user
confirms the figures. No network call, no LLM.
"""
from __future__ import annotations

import base64
import binascii
import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from datetime import datetime, timezone

from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from auth import require_user_id
from global_smb_scope import scoped_user
from global_markets.accounting import connections as conn
from global_markets.accounting.readers import AuthRefused, ConnectorError, NotConnected, Transient
from global_markets.smb import NOTICE_EN, NOTICE_FA, advisor, financial_intel, companies, demo, demo_company, enabled, export, importer, modules, shared, templates
from global_markets.smb.history import get_history, record_history
from global_markets.smb import company_analytics as _ca, dashboard as _dash, insights as _ins, scenario as _scn
from global_markets.smb.fields import CURRENCIES, MARKETS, MODULES, ORDER, spec
from global_markets.smb.store import CurrencyChangeError, CustomerStore, StoreCorrupt, StoreUnavailable
from global_markets.source_cache import data_root

router = APIRouter(prefix="/global/smb", tags=["BIAP Global SMB"])
MAX_B64 = 17 * 1024 * 1024


def _gate() -> None:
    if not enabled():
        raise HTTPException(status_code=404, detail="SMB modules disabled")


def _module(name: str) -> str:
    if name not in MODULES:
        raise HTTPException(status_code=404, detail="unknown module")
    return name


def _store() -> CustomerStore:
    return CustomerStore(data_root())


def _guard(fn):
    try:
        return fn()
    except StoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="encrypted store is not configured on this server") from exc
    except StoreCorrupt as exc:
        raise HTTPException(status_code=500, detail="stored data failed integrity check") from exc


def _decode(b64: str) -> bytes:
    try:
        return base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="contentBase64 is not valid base64") from exc


class DatasetRequest(BaseModel):
    rows: Optional[list[dict[str, Any]]] = Field(default=None, max_length=importer.MAX_ROWS)
    filename: Optional[str] = Field(default=None, max_length=200)
    contentBase64: Optional[str] = Field(default=None, max_length=MAX_B64)
    source: str = Field(default="manual", pattern="^(manual|csv|xlsx|pdf|accounting|demo)$")
    confirmed: bool = False
    dryRun: bool = False


class PdfRequest(BaseModel):
    contentBase64: str = Field(max_length=MAX_B64)


@router.get("/spec")
def get_spec(_: str = Depends(require_user_id)) -> dict:
    _gate()
    return {"modules": [spec(m) for m in ORDER], "notice": {"en": NOTICE_EN, "fa": NOTICE_FA}, "markets": ["NO", "SE", "DK", "FI"]}


class ProfileRequest(BaseModel):
    companyName: Optional[str] = Field(default=None, max_length=120)
    currency: str = Field(pattern="^(" + "|".join(CURRENCIES) + ")$")
    market: Optional[str] = Field(default=None, pattern="^(NO|SE|DK|FI)$")
    industry: Optional[str] = Field(default=None, max_length=60)
    country: Optional[str] = Field(default=None, pattern="^[A-Z]{2}$")
    companyType: Optional[str] = Field(default=None, pattern="^(smb|private|listed)$")
    sector: Optional[str] = Field(default=None, max_length=60)
    currencyAction: Optional[str] = Field(default=None, pattern="^(relabel|convert)$")
    rate: Optional[float] = Field(default=None, gt=0, le=1e9)       # only with currencyAction=convert: the rate the user typed


@router.get("/profile")
def get_profile(user: str = Depends(scoped_user)) -> dict:
    """The company profile (currency, market, name). Currency is asked once here and filled into every module that needs it."""
    _gate()
    return {"profile": companies.profile_view(_guard(lambda: _store().get_profile(user))), "currencies": list(CURRENCIES), "markets": list(MARKETS),
            "companyTypes": list(companies.COMPANY_TYPES)}


@router.put("/profile")
def put_profile(req: ProfileRequest, user: str = Depends(scoped_user)) -> dict:
    _gate()
    profile = {k: v for k, v in req.model_dump().items() if k not in ("currencyAction", "rate") and v not in (None, "")}
    store = _store()
    data = _guard(lambda: store.load(user))
    for keep in ("industry", "country", "companyType", "sector", "listing", "refresh"):   # a profile save that does not mention them must not erase them
        if keep not in profile and (data.get("profile") or {}).get(keep):
            profile[keep] = data["profile"][keep]
    old = (data.get("profile") or {}).get("currency")
    datasets = data.get("datasets") or {}
    if old and old != req.currency and datasets:
        if not req.currencyAction:
            return JSONResponse(status_code=409, content={
                "detail": f"Saved data is labelled {old}. Changing the currency to {req.currency} needs your decision: relabel (labels change, figures stay) or convert (figures multiplied by a rate you type).",
                "needsDecision": True, "from": old, "to": req.currency, "datasets": sorted(datasets), "actions": ["relabel", "convert"]})
        try:
            out = _guard(lambda: store.change_currency(user, profile, action=req.currencyAction, rate=req.rate))
        except CurrencyChangeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        companies.sync_from_profile(store, user, profile)
        return out
    saved = _guard(lambda: store.put_profile(user, profile))
    companies.sync_from_profile(store, user, profile)
    return {"profile": companies.profile_view(saved)}


RESEARCH_ENV = "BIAP_RESEARCH_USER_IDS"


def research_allowed(user: str) -> bool:
    """Research is only for user ids listed (comma separated) in the server setting named by RESEARCH_ENV. The list itself is never returned."""
    return user in {x.strip() for x in os.environ.get(RESEARCH_ENV, "").split(",") if x.strip()}


@router.get("/workspaces")
def get_workspaces(user: str = Depends(require_user_id)) -> dict:
    """The three BIAP workspaces and which ones this user may open. Research is licence-gated on the server."""
    _gate()
    ok = research_allowed(user)
    return {"workspaces": [
        {"id": "markets", "title": "BIAP Markets", "allowed": True},
        {"id": "smb", "title": "BIAP My Company (SMB)", "allowed": True},
        {"id": "research", "title": "BIAP Research (FDA)", "allowed": ok, **({} if ok else {"reason": "Research access is licensed and not enabled for this account."})},
    ], "default": "markets"}


@router.get("/history")
def get_history_route(user: str = Depends(scoped_user)) -> dict:
    """The active company's own analysis history (what was computed, imported, exported ...). Newest first, at most 50, no figures."""
    _gate()
    return {"history": _guard(lambda: get_history(_store(), user))}


# ---------------------------------------------------------------------- companies (real user id: the list belongs to the account, not to one company)
COUNTRIES = ("NO", "SE", "DK", "FI", "IS", "DE", "NL", "BE", "GB", "IE", "FR", "ES", "IT", "PT", "PL", "EE", "LV", "LT", "CH", "AT", "CZ", "US", "CA")


class CompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    currency: str = Field(pattern="^(" + "|".join(CURRENCIES) + ")$")
    industry: Optional[str] = Field(default=None, max_length=60)
    country: Optional[str] = Field(default=None, pattern="^[A-Z]{2}$")
    companyType: Optional[str] = Field(default=None, pattern="^(smb|private|listed)$")
    sector: Optional[str] = Field(default=None, max_length=60)


class CompanyUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    industry: Optional[str] = Field(default=None, max_length=60)
    country: Optional[str] = Field(default=None, pattern="^[A-Z]{2}$")
    companyType: Optional[str] = Field(default=None, pattern="^(smb|private|listed)$")       # switching the type never deletes saved data
    sector: Optional[str] = Field(default=None, max_length=60)


def _company_call(fn, *, missing_status: int = 404):
    """CompanyError -> 404 for an unknown company, 422 for a refused request (limit, demo misuse, main company)."""
    try:
        return _guard(fn)
    except companies.CompanyError as exc:
        status = 404 if str(exc) == "unknown company" else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@router.get("/companies")
def list_companies(user: str = Depends(require_user_id)) -> dict:
    _gate()
    out = _company_call(lambda: companies.list_companies(_store(), user))
    return {**out, "currencies": list(CURRENCIES), "countries": list(COUNTRIES)}


@router.post("/companies", status_code=201)
def create_company(req: CompanyCreate, user: str = Depends(require_user_id)) -> dict:
    _gate()
    return _company_call(lambda: companies.create_company(_store(), user, name=req.name, currency=req.currency, industry=req.industry, country=req.country,
                                                          company_type=req.companyType, sector=req.sector))


@router.put("/companies/{company_id}")
def update_company(company_id: str, req: CompanyUpdate, user: str = Depends(require_user_id)) -> dict:
    _gate()
    store = _store()
    entry = _company_call(lambda: companies.update_company(store, user, company_id, **req.model_dump()))       # also writes companyType/sector to the profile
    key = companies.scope_key(user, company_id)           # the company's own profile carries the same name/industry/country
    prof = _guard(lambda: store.get_profile(key))
    changes = {k: v for k, v in (("companyName", req.name), ("industry", req.industry), ("country", req.country)) if v}
    if changes:
        _guard(lambda: store.put_profile(key, {**prof, **changes}))
    return entry


@router.post("/companies/{company_id}/activate")
def activate_company(company_id: str, user: str = Depends(require_user_id)) -> dict:
    _gate()
    return {"active": _company_call(lambda: companies.set_active(_store(), user, company_id))}


@router.delete("/companies/{company_id}")
def delete_company(company_id: str, confirm: bool = False, user: str = Depends(require_user_id)) -> dict:
    """Deletes ONE company (its data, results, history and connections). Never the main company. Needs ``confirm=true``."""
    _gate()
    store = _store()
    _company_call(lambda: companies.get_company(store, user, company_id))
    if not confirm:
        raise HTTPException(status_code=422, detail="deleting a company removes all of its data: send confirm=true")
    return {"deleted": _company_call(lambda: companies.delete_company(store, user, company_id))}


# ---------------------------------------------------------------------- complete demo company (real user id; the demo is its own company, id "demo")
@router.post("/demo/company/load")
def demo_company_load(user: str = Depends(require_user_id)) -> dict:
    """Creates the fictional demo company and fills all nine modules (12 months). If it exists it is reset to the original data. Real companies are never touched."""
    _gate()
    return _company_call(lambda: demo_company.load(_store(), user))


@router.post("/demo/company/reset")
def demo_company_reset(user: str = Depends(require_user_id)) -> dict:
    _gate()
    store = _store()
    if not _guard(lambda: demo_company.exists(store, user)):
        raise HTTPException(status_code=404, detail="there is no demo company to reset")
    return _company_call(lambda: demo_company.load(store, user))


@router.delete("/demo/company")
def demo_company_delete(confirm: bool = False, user: str = Depends(require_user_id)) -> dict:
    """Removes the demo company only. Needs ``confirm=true``; real companies are not affected."""
    _gate()
    store = _store()
    if not confirm:
        raise HTTPException(status_code=422, detail="send confirm=true to delete the demo company")
    if not _guard(lambda: demo_company.exists(store, user)):
        return {"deleted": False}
    return {"deleted": _company_call(lambda: companies.delete_company(store, user, companies.DEMO))}


@router.get("/demo/workbook.xlsx")
def demo_workbook(_: str = Depends(require_user_id)) -> Response:
    """The complete demo dataset as one Excel workbook (one sheet per module, same layout the importer reads, plus a README)."""
    _gate()
    return Response(demo_company.build_workbook(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="Fjordbakeri-Demo-Company.xlsx"'})


@router.get("/suggestions/{module}")
def get_suggestions(module: str, period: str = "", user: str = Depends(scoped_user)) -> dict:
    """Values already saved for this company that this module may reuse for ``period`` (same definition, same period, same currency). Suggestions only."""
    _gate()
    _module(module)
    data = _guard(lambda: _store().load(user))
    cur = (data.get("profile") or {}).get("currency")
    return {"module": module, "period": period, "suggestions": shared.suggestions(data.get("datasets", {}), module, period, cur)}


@router.get("/templates/{module}.csv")
def get_template(module: str, _: str = Depends(scoped_user)) -> Response:
    _gate()
    return Response(templates.csv_template(_module(module)), media_type="text/csv; charset=utf-8")


@router.get("/templates.xlsx")
def get_workbook(_: str = Depends(scoped_user)) -> Response:
    _gate()
    return Response(templates.xlsx_template(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/demo/{module}")
def get_demo(module: str, _: str = Depends(scoped_user)) -> dict:
    """Fictional demo rows (from the fixture files). Not saved: the app puts them in the form and the user saves."""
    _gate()
    return demo.demo(_module(module))


@router.post("/export/xlsx")
def export_xlsx(user: str = Depends(scoped_user)) -> dict:
    """Excel workbook of the user's saved, confirmed datasets (data, results and native charts)."""
    _gate()
    data = _guard(lambda: _store().load(user))
    datasets = data.get("datasets", {})
    if not export.included_modules(datasets):
        raise HTTPException(status_code=422, detail="nothing to export: save and confirm data for at least one module first")
    content = export.build_workbook(datasets, profile=data.get("profile"))
    record_history(_store(), user, "export", None, "Excel workbook exported")
    return {"filename": f"BIAP-My-Company-{datetime.now(timezone.utc):%Y%m%d}.xlsx", "contentBase64": base64.b64encode(content).decode()}


@router.get("/advisor")
def get_advisor(user: str = Depends(scoped_user)) -> dict:
    """BIAP Business Advisor: one integrated, rule-based reading of the saved modules (no AI service). Read only: nothing is stored."""
    _gate()
    data = _guard(lambda: _store().load(user))
    out = advisor.analyze(data.get("datasets", {}), data.get("profile"), public=data.get("public"))
    if out.get("available"):
        record_history(_store(), user, "advisor", None, "Business Advisor analysis run")
    return out


@router.post("/advisor/export/xlsx")
def advisor_export_xlsx(user: str = Depends(scoped_user)) -> dict:
    """Comprehensive Excel report: advisor sheets first, then the module data, results and native charts."""
    _gate()
    data = _guard(lambda: _store().load(user))
    datasets = data.get("datasets", {})
    adv = advisor.analyze(datasets, data.get("profile"), public=data.get("public"))
    if not adv.get("available"):
        raise HTTPException(status_code=422, detail="nothing to report: save and confirm data for at least one module first")
    keep = {m: datasets[m] for m in export.included_modules(datasets) if (datasets[m].get("source") == "demo") == bool(adv["sample"])}
    content = export.build_workbook(keep, adv, profile=data.get("profile"))
    record_history(_store(), user, "export", None, "Business Advisor Excel report exported")
    return {"filename": f"BIAP-Business-Advisor-{datetime.now(timezone.utc):%Y%m%d}.xlsx", "contentBase64": base64.b64encode(content).decode()}


# ---------------------------------------------------------------------- management intelligence, dashboard, what-if (read only, rule based)
class ScenarioChanges(BaseModel):
    priceChangePct: Optional[float] = Field(default=None, allow_inf_nan=False)
    volumeChangePct: Optional[float] = Field(default=None, allow_inf_nan=False)
    costChangePct: Optional[float] = Field(default=None, allow_inf_nan=False)
    adBudgetChangePct: Optional[float] = Field(default=None, allow_inf_nan=False)
    marginChangePct: Optional[float] = Field(default=None, allow_inf_nan=False)
    cashChange: Optional[float] = Field(default=None, allow_inf_nan=False)
    debtChange: Optional[float] = Field(default=None, allow_inf_nan=False)


class ScenarioRequest(BaseModel):
    changes: ScenarioChanges


@router.get("/insights/{module}")
def get_insight(module: str, user: str = Depends(scoped_user)) -> dict:
    """Management reading of one module (executive summary, findings, positives, risks, comparison, actions, gaps). Rule based; nothing is stored."""
    _gate()
    _module(module)
    data = _guard(lambda: _store().load(user))
    used, _sample = _ins.select(data.get("datasets", {}))
    return _ins.insight(module, used.get(module), data.get("profile"))


@router.get("/insights")
def get_insights(user: str = Depends(scoped_user)) -> dict:
    _gate()
    data = _guard(lambda: _store().load(user))
    return _ins.all_insights(data.get("datasets", {}), data.get("profile"))


@router.get("/dashboard")
def get_dashboard(user: str = Depends(scoped_user)) -> dict:
    """My Company dashboard: revenue, costs, profit, growth, liquidity, health tiles (null plus reason when the data is missing), alerts and module status."""
    _gate()
    data = _guard(lambda: _store().load(user))
    return _dash.build(data.get("datasets", {}), data.get("profile"))


@router.post("/scenario")
def post_scenario(req: ScenarioRequest, user: str = Depends(scoped_user)) -> dict:
    """What-if Simulation on the saved figures. Computes on copies; saves nothing and changes nothing."""
    _gate()
    data = _guard(lambda: _store().load(user))
    try:
        return _scn.simulate(data.get("datasets", {}), data.get("profile"), req.changes.model_dump())
    except _scn.ScenarioRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/pdf/extract")
def pdf_extract(req: PdfRequest, _: str = Depends(scoped_user)) -> dict:
    _gate()
    try:
        return importer.extract_pdf(_decode(req.contentBase64))
    except importer.ImportRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/datasets/{module}")
def put_dataset(module: str, req: DatasetRequest, user: str = Depends(scoped_user)) -> dict:
    _gate()
    _module(module)
    profile = _guard(lambda: _store().get_profile(user))
    defaults = {"currency": profile.get("currency")} if module == "risk" else {}      # the currency comes from the company profile unless the data states one
    if req.source == "demo" and not req.dryRun:
        existing = _guard(lambda: _store().get_dataset(user, module))
        if existing and existing.get("source") != "demo":
            raise HTTPException(status_code=409, detail="real data is saved for this module: sample data is never mixed with it. Delete the real data first if you want the sample.")
    try:
        if req.contentBase64:
            content = _decode(req.contentBase64)
            name = (req.filename or "").lower()
            if name.endswith(".csv"):
                result, source = importer.from_csv(module, content, defaults), "csv"
            elif name.endswith(".xlsx"):
                result, source = importer.from_excel(module, content, defaults), "xlsx"
            else:
                raise HTTPException(status_code=422, detail="file must be .csv or .xlsx (for PDF use /pdf/extract, review, then send the confirmed rows)")
        elif req.rows is not None:
            result, source = importer.from_records(module, req.rows, defaults), req.source
        else:
            raise HTTPException(status_code=422, detail="send rows or a file")
    except importer.ImportRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if companies.is_demo_scope(user) and source != "demo" and not req.dryRun:
        raise HTTPException(status_code=409, detail="this is the demo company: real figures are never saved into it. Create or select your own company.")
    if source in ("pdf", "accounting") and not req.confirmed:
        raise HTTPException(status_code=422, detail="figures read from a PDF or an accounting system must be confirmed by the user before they are saved")
    out = {"module": module, "source": source, "ok": result["ok"], "rowCount": len(result["rows"]), "issues": result["issues"][:50],
           "missingColumns": result["missingColumns"], "unknownColumns": result["unknownColumns"], "saved": False}
    if result["ok"] and not req.dryRun:
        row_cur = {str(r.get("currency")).upper() for r in result["rows"] if r.get("currency")}
        ds_cur = next(iter(row_cur)) if len(row_cur) == 1 else profile.get("currency")
        out["dataset"] = _guard(lambda: _store().put_dataset(user, module, result["rows"], source=source, confirmed=True, extra={"currency": ds_cur}))
        out["saved"] = True
        record_history(_store(), user, "import", module, f"Saved {len(result['rows'])} rows for {MODULES[module].en} ({source})")
    return out


@router.get("/datasets")
def list_datasets(user: str = Depends(scoped_user)) -> dict:
    _gate()
    return {"datasets": _guard(lambda: _store().list_datasets(user))}


@router.get("/datasets/{module}")
def get_dataset(module: str, user: str = Depends(scoped_user)) -> dict:
    _gate()
    data = _guard(lambda: _store().get_dataset(user, _module(module)))
    if not data:
        raise HTTPException(status_code=404, detail="no data saved for this module")
    return {"module": module, **data}


@router.delete("/datasets/{module}")
def delete_dataset(module: str, user: str = Depends(scoped_user)) -> dict:
    _gate()
    return {"deleted": _guard(lambda: _store().delete_dataset(user, _module(module)))}


@router.post("/compute/{module}")
def compute(module: str, user: str = Depends(scoped_user)) -> dict:
    _gate()
    data = _guard(lambda: _store().get_dataset(user, _module(module)))
    if not data or not data.get("confirmed"):
        return {"module": module, "available": False, "reason": "needs_private_data", "missingColumns": [c.name for c in MODULES[module].columns if c.required],
                "notice": {"en": NOTICE_EN, "fa": NOTICE_FA}}
    result = modules.compute(module, data["rows"])
    record_history(_store(), user, "compute", module, f"Calculated {MODULES[module].en}" + (" (sample data)" if data.get("source") == "demo" else ""))
    out = {**result, "inputRows": len(data["rows"]), "source": data.get("source"), "sample": data.get("source") == "demo", "improve": shared.improve(module, data["rows"]), "notice": {"en": NOTICE_EN, "fa": NOTICE_FA}}
    if module == "risk":
        full = _guard(lambda: _store().load(user))
        financial_intel.attach(out, full.get("datasets", {}), full.get("profile"), full.get("public"))
    return out


# ---------------------------------------------------------------------- company twins of the Markets-side modules (SQL, EDA, anomaly, strategy); read only
class QueryRequest(BaseModel):
    sql: str = Field(max_length=600)


@router.get("/analytics/catalog")
def analytics_catalog(user: str = Depends(scoped_user)) -> dict:
    """SQL / Data Query for a company without an issuer: the saved tables, their columns and example queries."""
    _gate()
    return _ca.catalog(_guard(lambda: _store().load(user)).get("datasets", {}))


@router.post("/analytics/query")
def analytics_query(req: QueryRequest, user: str = Depends(scoped_user)) -> dict:
    """Runs one read-only SELECT over the saved rows in Python (the text never reaches a database)."""
    _gate()
    data = _guard(lambda: _store().load(user))
    try:
        return _ca.run_query(data.get("datasets", {}), req.sql)
    except _ca.QueryError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/analytics/eda")
def analytics_eda(user: str = Depends(scoped_user)) -> dict:
    _gate()
    return _ca.eda(_guard(lambda: _store().load(user)).get("datasets", {}))


@router.get("/analytics/anomalies")
def analytics_anomalies(user: str = Depends(scoped_user)) -> dict:
    _gate()
    return _ca.anomalies(_guard(lambda: _store().load(user)).get("datasets", {}))


@router.get("/analytics/strategy")
def analytics_strategy(user: str = Depends(scoped_user)) -> dict:
    _gate()
    data = _guard(lambda: _store().load(user))
    return _ca.strategy(data.get("datasets", {}), data.get("profile"), data.get("public"))


# ---------------------------------------------------------------------- accounting connections (read only)
def _service() -> "conn.ConnectionService":
    return conn.ConnectionService(_store())


def _provider(name: str) -> str:
    if name not in conn.PROVIDERS:
        raise HTTPException(status_code=404, detail="unknown provider")
    return name


def _connector(fn, provider: Optional[str] = None):
    """Maps connector failures to clear answers: missing server credentials 503 (names only), provider outage 502, refused or expired access 422 with
    ``needsReconnect`` (not 401: that status means "your BIAP login is invalid" to the app), no connection 409, anything else 422."""
    if provider in conn.PROVIDERS and not conn.configured(provider):
        return JSONResponse(status_code=503, content={"detail": f"{conn.PROVIDERS[provider]['label']} is not set up on this server: required server settings are missing",
                                                     "missingEnv": conn.missing_env(provider)})
    try:
        return _guard(fn)
    except Transient as exc:
        raise HTTPException(status_code=502, detail=f"The accounting provider is not reachable right now: {exc}. Try again later.") from exc
    except AuthRefused as exc:
        return JSONResponse(status_code=422, content={"detail": str(exc), "needsReconnect": True, "providerStatus": 401})
    except NotConnected as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ConnectorError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _no_demo_connection(scope: str) -> None:
    if companies.is_demo_scope(scope):
        raise HTTPException(status_code=409, detail="the demo company has no accounting connection: select your own company to connect an accounting system")


class ConnectRequest(BaseModel):
    employeeToken: Optional[str] = Field(default=None, max_length=300)       # Tripletex only: the customer's own employee token


class ImportRequest(BaseModel):
    module: str = Field(pattern="^(risk|kpi)$")
    period: Optional[str] = Field(default=None, pattern=r"^\d{4}$")
    company: Optional[str] = Field(default=None, max_length=100)


@router.get("/connections")
def connections_status(user: str = Depends(scoped_user)) -> dict:
    _gate()
    return {"connections": _connector(lambda: _service().status(user)), "notConnectedSystems": conn.ConnectionService.unverified_status(), "readOnly": True,
            "note": "BIAP only reads figures. It never posts, pays or changes anything in your accounting system."}


@router.post("/connections/{provider}/start")
def connections_start(provider: str, req: ConnectRequest, user: str = Depends(scoped_user)) -> dict:
    _gate()
    _no_demo_connection(user)
    return _connector(lambda: _service().start(user, _provider(provider), employee_token=req.employeeToken), provider)


@router.get("/connections/{provider}/callback", response_class=HTMLResponse)
def connections_callback(provider: str, request: Request) -> HTMLResponse:
    """The provider's redirect target. No login header here: the single-use state ties it to the user who started the flow. Shows no input back."""
    _gate()
    _provider(provider)
    ok = True
    try:
        _guard(lambda: _service().callback(provider, dict(request.query_params)))
    except (ConnectorError, HTTPException):
        ok = False
    text = "Connected. You can close this window and return to the app." if ok else "The connection was not completed. Close this window and try again from the app."
    return HTMLResponse(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>BIAP</title><body style='font-family:sans-serif;padding:24px'><p>{text}</p>", status_code=200 if ok else 400)


@router.post("/connections/{provider}/import")
def connections_import(provider: str, req: ImportRequest, user: str = Depends(scoped_user)) -> dict:
    """Reads figures (GET only) and returns a PROPOSAL. Nothing is saved: the app shows it, the user confirms, then PUT /datasets with source=accounting."""
    _gate()
    _no_demo_connection(user)
    return _connector(lambda: _service().import_proposal(user, _provider(provider), req.module, period=req.period, company=req.company), provider)


class SelectRequest(BaseModel):
    company: str = Field(min_length=1, max_length=100)


@router.get("/connections/{provider}/companies")
def connections_companies(provider: str, user: str = Depends(scoped_user)) -> dict:
    """Companies the connected login can read. 409 if not connected."""
    _gate()
    out = _connector(lambda: _service().companies(user, _provider(provider)), provider)
    return out if isinstance(out, JSONResponse) else {"companies": out}


@router.post("/connections/{provider}/select")
def connections_select(provider: str, req: SelectRequest, user: str = Depends(scoped_user)) -> dict:
    _gate()
    out = _connector(lambda: _service().select_company(user, _provider(provider), req.company), provider)
    return out if isinstance(out, JSONResponse) else {"company": out}


@router.post("/connections/{provider}/sync")
def connections_sync(provider: str, req: ImportRequest, user: str = Depends(scoped_user)) -> dict:
    """Same read-only proposal as /import for the selected company; records lastSyncAt. Nothing is saved: the user must confirm."""
    _gate()
    _no_demo_connection(user)
    return _connector(lambda: _service().sync(user, _provider(provider), req.module, period=req.period, company=req.company), provider)


@router.delete("/connections/{provider}")
def connections_delete(provider: str, user: str = Depends(scoped_user)) -> dict:
    _gate()
    return {"deleted": _connector(lambda: _service().disconnect(user, _provider(provider))),
            "note": "Stored access was deleted here. You can also remove the app's access in your accounting system's settings."}
