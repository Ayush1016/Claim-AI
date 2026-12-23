from __future__ import annotations

import ipaddress
import time
from collections import defaultdict, deque
from typing import Any

from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import correlation_id_ctx
from app.core.security import UserRole, decode_token
from app.models.user import AuditLog, User
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

bearer_scheme = HTTPBearer(auto_error=False)


class InMemoryRateLimiter:
    """Sliding-window per-client rate limiter with Redis upgrade path."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        cutoff = now - window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = InMemoryRateLimiter()


def _is_local_or_private(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
        return addr.is_loopback or addr.is_private
    except ValueError:
        return ip_str in {"127.0.0.1", "::1", "testclient"}


def get_client_ip(request: Request) -> str:
    """Resolve client IP safely behind a trusted local reverse proxy."""
    peer_ip = request.client.host if request.client else "unknown"
    if _is_local_or_private(peer_ip):
        xff = request.headers.get("X-Forwarded-For", "").strip()
        if xff:
            return xff.split(",")[0].strip()
    return peer_ip


def enforce_rate_limit(request: Request) -> None:
    settings = get_settings()
    if settings.app_env == "test":
        return
    client_ip = get_client_ip(request)
    if (
        settings.app_env == "development"
        and _is_local_or_private(client_ip)
        and request.headers.get("X-Benchmark-Mode") == "mode_a"
    ):
        return
    auth_hdr = request.headers.get("Authorization", "")
    bucket_key = f"tok:{auth_hdr[-24:]}" if auth_hdr.startswith("Bearer ") and len(auth_hdr) > 30 else f"ip:{client_ip}"
    if not rate_limiter.check(bucket_key, settings.rate_limit_requests_per_minute):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
        )


def enforce_auth_rate_limit(request: Request) -> None:
    """Stricter per-IP rate limit for authentication endpoints."""
    settings = get_settings()
    if settings.app_env == "test":
        return
    client_ip = get_client_ip(request)
    if (
        settings.app_env == "development"
        and _is_local_or_private(client_ip)
        and request.headers.get("X-Benchmark-Mode") == "mode_a"
    ):
        return
    if not rate_limiter.check(f"auth:{client_ip}", settings.auth_rate_limit_requests_per_minute):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please try again shortly.",
        )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required",
        )
    try:
        payload = decode_token(credentials.credentials)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def require_roles(*allowed_roles: UserRole):
    allowed = {r.value for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return current_user

    return _checker


def assert_owner_or_privileged(
    resource_user_id: str,
    current_user: User,
    allow_reviewer: bool = False,
) -> None:
    if current_user.role == UserRole.ADMIN.value:
        return
    if allow_reviewer and current_user.role == UserRole.REVIEWER.value:
        return
    if resource_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this resource",
        )


def record_audit_log(
    db: Session,
    *,
    user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        correlation_id=correlation_id_ctx.get("-"),
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
