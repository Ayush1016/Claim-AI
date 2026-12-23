from __future__ import annotations

import asyncio
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.api.deps import enforce_rate_limit
from app.api.v1 import (
    appeals,
    auth,
    chat,
    claims,
    documents,
    health,
    notifications,
    ops,
    policies,
    users,
)
from app.claim_engine.workflow import periodic_deadline_scheduler
from app.core.config import ROOT_DIR, get_settings
from app.core.logging import configure_logging, correlation_id_ctx, get_logger, mock_llm_ctx
from app.core.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL

logger = get_logger("claimai.main")


def _resolve_static_dir() -> Path | None:
    env_dir = os.getenv("STATIC_FILES_DIR")
    candidates = [
        Path(env_dir) if env_dir else None,
        Path("/app/static"),
        ROOT_DIR / "frontend" / "dist",
    ]
    for candidate in candidates:
        if candidate and (candidate / "index.html").is_file():
            return candidate.resolve()
    return None


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.database_url.startswith("sqlite"):
        import app.models  # noqa: F401
        from app.core.database import Base, get_engine

        Base.metadata.create_all(bind=get_engine())

    stop_event = asyncio.Event()
    scheduler_task: asyncio.Task | None = None
    if settings.app_env != "test":
        from app.rag.embeddings import get_embedding_service

        threading.Thread(target=get_embedding_service()._ensure_model, daemon=True).start()
        scheduler_task = asyncio.create_task(periodic_deadline_scheduler(stop_event))

    logger.info("claimai_startup", env=settings.app_env, version=settings.app_version)
    try:
        yield
    finally:
        stop_event.set()
        if scheduler_task is not None:
            scheduler_task.cancel()
            with suppress(asyncio.CancelledError):
                await scheduler_task
        logger.info("claimai_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    is_prod = settings.app_env == "production"
    app = FastAPI(
        title="ClaimAI API",
        version=settings.app_version,
        description=(
            "ClaimAI — AI-Powered Health Insurance Claim Intelligence and Reimbursement Platform. "
            "Provides evidence-backed advisory assessments and is not an insurer, TPA, or medical authority."
        ),
        openapi_url=None if is_prod else f"{settings.api_v1_prefix}/openapi.json",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID", "Idempotency-Key"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        token = correlation_id_ctx.set(req_id)
        use_mock = settings.app_env == "development" and request.headers.get("X-Benchmark-Mode") == "mode_a"
        mock_token = mock_llm_ctx.set(use_mock)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            duration = time.perf_counter() - start
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                path=request.url.path,
                status_code=str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method, path=request.url.path
            ).observe(duration)
            response.headers["X-Correlation-ID"] = req_id
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
            return response
        finally:
            mock_llm_ctx.reset(mock_token)
            correlation_id_ctx.reset(token)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": "validation_error",
                "detail": exc.errors(),
                "correlation_id": correlation_id_ctx.get("-"),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception):
        logger.exception("unhandled_exception", error_type=type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "internal_server_error",
                "detail": "An unexpected error occurred.",
                "correlation_id": correlation_id_ctx.get("-"),
            },
        )

    @app.get("/health", include_in_schema=False)
    def root_health() -> PlainTextResponse:
        return PlainTextResponse("healthy")

    api_deps = [Depends(enforce_rate_limit)]
    app.include_router(health.router, prefix=settings.api_v1_prefix)
    app.include_router(auth.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(users.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(documents.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(policies.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(claims.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(appeals.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(chat.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(notifications.router, prefix=settings.api_v1_prefix, dependencies=api_deps)
    app.include_router(ops.router, prefix=settings.api_v1_prefix, dependencies=api_deps)

    static_dir = _resolve_static_dir()
    if static_dir is not None:
        assets_dir = static_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or (is_prod and full_path.rstrip("/") in {"docs", "redoc"}):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
            if full_path:
                candidate = (static_dir / full_path).resolve()
                if str(candidate).startswith(str(static_dir)) and candidate.is_file():
                    return FileResponse(str(candidate))
            return FileResponse(str(static_dir / "index.html"))

    return app


app = create_app()
