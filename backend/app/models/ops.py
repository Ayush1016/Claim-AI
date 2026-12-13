from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import GUID, JSONDict, TimestampMixin, UUIDMixin


class BackgroundJob(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "background_jobs"

    user_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False, index=True)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentExecution(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "agent_executions"

    claim_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="SET NULL"), nullable=True, index=True
    )
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    workflow_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    step_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    state_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class LLMUsage(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "llm_usage"

    user_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="success", nullable=False)


class EvaluationRun(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "evaluation_runs"

    suite_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    dataset_split: Mapped[str] = mapped_column(String(32), default="held_out", nullable=False)
    dataset_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    model_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)
    report_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)


class BenchmarkRun(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "benchmark_runs"

    mode: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # mode_a | mode_b | mode_c
    profile_name: Mapped[str] = mapped_column(String(80), nullable=False)
    total_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    rps: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    p50_ms: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    p95_ms: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    p99_ms: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)
    report_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
