"""SMB V2 routes (forecast and scenario comparison). Scoped like the other SMB routers: every call reads only the caller's own company file and writes nothing."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from global_smb_routes import ScenarioChanges, _gate, _guard, _store
from global_smb_scope import scoped_user
from global_markets.smb import forecast as _fc, scenario as _scn

router = APIRouter(prefix="/global/smb", tags=["BIAP Global SMB"])


@router.get("/forecast")
def get_forecast(horizon: int = Query(6), fixedCosts: Optional[float] = Query(default=None, allow_inf_nan=False, gt=0), user: str = Depends(scoped_user)) -> dict:
    """Backtested forecast of revenue, entered costs, profit, cash flow and customers for 3, 6 or 12 months, plus break-even and sensitivity. Read only."""
    _gate()
    if horizon not in (3, 6, 12):
        raise HTTPException(status_code=422, detail="horizon must be 3, 6 or 12")
    data = _guard(lambda: _store().load(user))
    return _fc.forecast(data.get("datasets", {}), data.get("profile"), horizon, fixedCosts)


class ScenarioForecastRequest(BaseModel):
    changes: ScenarioChanges
    horizon: Optional[int] = Field(default=6)


@router.post("/scenario/forecast")
def post_scenario_forecast(req: ScenarioForecastRequest, user: str = Depends(scoped_user)) -> dict:
    """The what-if Simulation plus its effect on the revenue and cost forecast. Works on copies; saves nothing."""
    _gate()
    data = _guard(lambda: _store().load(user))
    try:
        return _scn.simulate_with_forecast(data.get("datasets", {}), data.get("profile"), req.changes.model_dump(), req.horizon)
    except _scn.ScenarioRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
