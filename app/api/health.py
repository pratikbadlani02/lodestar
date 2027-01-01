"""Health check endpoints."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.db import check_db
from app.core.logging import get_logger
from app.core.schemas import HealthCheck, HealthOverview
from app.core.security import get_current_user, limiter
from app.services.broker import AlpacaError, get_broker
from app.services.control import check_redis
from app.tasks import monitor_health

router = APIRouter(prefix="/health", tags=["Health"])
logger = get_logger(__name__)


class ClientError(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    kind: Literal['route', 'api']
    area: Literal['workspace', 'backtests', 'backtest-compare', 'portfolio-lab', 'optimizer', 'strategies',
                  'market', 'analytics', 'subsectors', 'watchlists', 'orders', 'positions', 'account', 'alerts', 'other']
    status: int | None = Field(default=None, ge=500, le=599)

    @model_validator(mode='after')
    def validate_status(self):
        if self.kind == 'route' and self.status is not None:
            raise ValueError('Only API failures have an HTTP status.')
        return self


@router.post('/client-error', status_code=204, dependencies=[Depends(get_current_user)])
@limiter.limit('10/minute')
async def client_error(request: Request, report: ClientError) -> Response:
    logger.warning('client_error', **report.model_dump())
    return Response(status_code=204)


@router.get("", response_model=HealthOverview)
async def health_overview() -> HealthOverview:
    checks: dict[str, HealthCheck] = {}

    # DB
    try:
        latency = await check_db()
        checks["database"] = HealthCheck(status="ok", service="postgresql", latency_ms=latency)
    except Exception as e:
        checks["database"] = HealthCheck(status="fail", service="postgresql", latency_ms=None)

    # Redis
    try:
        latency = await check_redis()
        checks["redis"] = HealthCheck(status="ok", service="redis", latency_ms=latency)
    except Exception:
        checks["redis"] = HealthCheck(status="fail", service="redis", latency_ms=None)

    # Broker
    try:
        broker = get_broker()
        await broker.get_clock()
        checks["broker"] = HealthCheck(status="ok", service="alpaca")
    except AlpacaError:
        checks["broker"] = HealthCheck(status="fail", service="alpaca")
    except Exception:
        checks["broker"] = HealthCheck(status="unknown", service="alpaca")

    now = datetime.now(timezone.utc)
    checks["position_monitor"] = monitor_health(now)
    overall = "ok" if all(c.status == "ok" for c in checks.values()) else "degraded"

    return HealthOverview(
        status=overall,
        timestamp=now,
        checks=checks,
    )


@router.get("/live")
async def liveness() -> dict:
    """Lightweight liveness probe — no dependencies."""
    return {"status": "alive", "timestamp": datetime.now(timezone.utc).isoformat()}
