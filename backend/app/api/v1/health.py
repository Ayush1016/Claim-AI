from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Response, status
import redis

from app.core.config import get_settings
from app.core.database import check_db_connectivity
from app.observability.metrics import get_prometheus_metrics

router = APIRouter(tags=["Health & Metrics"])


@router.get("/health/live")
def liveness() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "alive",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }


@router.get("/health/ready")
def readiness(response: Response) -> dict[str, Any]:
    settings = get_settings()
    db_ok, db_msg = check_db_connectivity()

    redis_ok = False
    redis_msg = "not checked"
    try:
        r = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1.5)
        redis_ok = bool(r.ping())
        redis_msg = "ok" if redis_ok else "ping failed"
    except Exception as exc:
        redis_msg = str(exc)

    storage_ok = Path(settings.storage_path).exists()

    overall_ready = db_ok and storage_ok and (redis_ok or settings.app_env in {"test", "development"})
    if not overall_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if overall_ready else "degraded",
        "dependencies": {
            "database": {"ok": db_ok, "detail": db_msg},
            "redis": {"ok": redis_ok, "detail": redis_msg},
            "storage": {"ok": storage_ok, "path": settings.storage_path},
        },
    }


@router.get("/metrics")
def metrics() -> Response:
    data, content_type = get_prometheus_metrics()
    return Response(content=data, media_type=content_type)
