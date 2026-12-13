from __future__ import annotations

import logging
import sys
from collections.abc import MutableMapping
from contextvars import ContextVar
from typing import Any, cast

import structlog

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")
mock_llm_ctx: ContextVar[bool] = ContextVar("mock_llm_ctx", default=False)

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "api_key",
    "openrouter_api_key",
    "secret",
    "jwt_secret",
    "smtp_password",
    "raw_document_text",
    "raw_prompt",
}


def redact_sensitive_fields(
    _: Any, __: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Redact sensitive keys from structured logs."""
    for key in list(event_dict.keys()):
        if key.lower() in SENSITIVE_KEYS or any(
            s in key.lower() for s in ("secret", "password", "api_key", "token")
        ):
            event_dict[key] = "[REDACTED]"
    return event_dict


def add_correlation_id(
    _: Any, __: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    event_dict["correlation_id"] = correlation_id_ctx.get("-")
    return event_dict


def configure_logging(log_level: str = "INFO") -> None:
    """Configure structured JSON logging via structlog."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            add_correlation_id,
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.processors.TimeStamper(fmt="iso"),
            redact_sensitive_fields,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "claimai") -> structlog.stdlib.BoundLogger:
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))
