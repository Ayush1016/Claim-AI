from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.database import check_db_connectivity
from app.core.metrics import get_prometheus_metrics
from fastapi import APIRouter, Response, status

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
    storage_ok = Path(settings.storage_path).exists()

    overall_ready = db_ok and storage_ok
    if not overall_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if overall_ready else "degraded",
        "dependencies": {
            "database": {"ok": db_ok, "detail": db_msg},
            "storage": {"ok": storage_ok, "path": settings.storage_path},
        },
    }


@router.get("/metrics")
def metrics() -> Response:
    data, content_type = get_prometheus_metrics()
    return Response(content=data, media_type=content_type)
