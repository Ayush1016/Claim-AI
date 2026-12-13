from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.deps import enforce_rate_limit
from app.api.v1 import appeals, auth, chat, claims, documents, health, notifications, ops, policies, users
from app.core.config import get_settings
from app.core.logging import configure_logging, correlation_id_ctx, get_logger
from app.observability.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL

logger = get_logger("claimai.main")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.database_url.startswith("sqlite"):
        import app.models  # noqa: F401
        from app.core.database import Base, get_engine

        Base.metadata.create_all(bind=get_engine())
    if settings.app_env != "test":
        import threading
        from app.rag.embeddings import get_embedding_service

        threading.Thread(target=get_embedding_service()._ensure_model, daemon=True).start()
    logger.info("claimai_startup", env=settings.app_env, version=settings.app_version)
    yield
    logger.info("claimai_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ClaimAI API",
        version=settings.app_version,
        description=(
            "ClaimAI — AI-Powered Health Insurance Claim Intelligence and Reimbursement Platform. "
            "Provides evidence-backed advisory assessments and is not an insurer, TPA, or medical authority."
        ),
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        token = correlation_id_ctx.set(req_id)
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
            return response
        finally:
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

    return app


app = create_app()
