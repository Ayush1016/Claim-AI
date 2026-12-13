from __future__ import annotations

import asyncio
from decimal import Decimal

import pytest
from pydantic import BaseModel

from app.anomaly_detection.detector import InvoiceRecord, run_ml_anomaly_checks
from app.core.config import get_settings
from app.llm.provider import (
    CircuitBreaker,
    DailyBudgetTracker,
    MockLLMProvider,
    OpenRouterLLMProvider,
    generate_structured_output,
)
from app.workers.celery_app import celery_app


class SampleOut(BaseModel):
    status: str
    confidence: float


@pytest.mark.unit
def test_circuit_breaker_and_daily_budget() -> None:
    cb = CircuitBreaker(failure_threshold=2, reset_timeout_seconds=60)
    assert cb.allow_request() is True
    cb.record_failure()
    assert cb.allow_request() is True
    cb.record_failure()
    assert cb.allow_request() is False
    cb.record_success()
    assert cb.allow_request() is True

    budget = DailyBudgetTracker()
    assert budget.check_and_increment(2) is True
    assert budget.check_and_increment(2) is True
    assert budget.check_and_increment(2) is False
    assert budget.current_count == 2


@pytest.mark.unit
def test_structured_output_validation_and_stream() -> None:
    mock = MockLLMProvider()
    parsed, _, err = asyncio.run(
        generate_structured_output(
            mock, [{"role": "user", "content": "Return json schema"}], SampleOut
        )
    )
    assert err is None
    assert parsed is not None
    assert parsed.status == "ok"

    async def _collect() -> str:
        parts = []
        async for chunk in mock.stream_chat([{"role": "user", "content": "Hello"}]):
            parts.append(chunk)
        return "".join(parts)

    out = asyncio.run(_collect())
    assert "policy" in out.lower()


@pytest.mark.unit
def test_openrouter_missing_key_and_budget_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    prov = OpenRouterLLMProvider()
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        asyncio.run(prov.chat([{"role": "user", "content": "test"}]))

    monkeypatch.setattr(settings, "openrouter_api_key", "sk-test-dummy")
    monkeypatch.setattr(settings, "llm_daily_request_budget", 1)
    prov2 = OpenRouterLLMProvider()
    prov2.budget.check_and_increment(1)
    with pytest.raises(RuntimeError, match="budget exhausted"):
        asyncio.run(prov2.chat([{"role": "user", "content": "test"}]))


@pytest.mark.unit
def test_ml_anomaly_checks_and_celery_config() -> None:
    recs = [
        InvoiceRecord(document_id="d1", file_hash="h1", invoice_number="INV-2026-1001", total_amount_inr=Decimal("950000")),
        InvoiceRecord(document_id="d2", file_hash="h2", invoice_number="INV-2026-1002", total_amount_inr=Decimal("12000")),
    ]
    ref_amounts = [10000.0, 12000.0, 11500.0, 9500.0, 13000.0, 10500.0, 11000.0, 12500.0, 10200.0, 11800.0]
    findings = run_ml_anomaly_checks(recs, reference_amounts=ref_amounts)
    types = {f.anomaly_type for f in findings}
    assert "fuzzy_duplicate_invoice" in types
    assert "statistical_amount_outlier" in types
    assert celery_app.main == "claimai"


@pytest.mark.unit
def test_pgvector_dialect_registration_and_llm_singleton(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx
    from sqlalchemy.dialects.postgresql.base import ischema_names
    import app.models.base  # noqa: F401
    from app.llm.provider import get_llm_provider, reset_llm_provider

    # BUG-01 regression: PostgreSQL dialect must recognize 'vector' column type
    assert "vector" in ischema_names

    # BUG-02 regression: get_llm_provider() must preserve singleton state across calls
    settings = get_settings()
    monkeypatch.setattr(settings, "enable_mock_llm", False)
    monkeypatch.setattr(settings, "llm_provider", "openrouter")
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-test-singleton")
    reset_llm_provider()
    p1 = get_llm_provider()
    p2 = get_llm_provider()
    assert p1 is p2

    # BUG-02 regression: HTTP 404 model must switch to fallback immediately (1 attempt, no 3x backoff)
    called_models: list[str] = []

    async def _fake_post(self_client, url: str, headers=None, json=None):
        called_models.append(json["model"])
        req = httpx.Request("POST", url)
        if json["model"] == settings.openrouter_model:
            return httpx.Response(404, request=req, json={"error": "model not found"})
        return httpx.Response(
            200,
            request=req,
            json={"choices": [{"message": {"content": "Fallback answer"}}], "usage": {}},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", _fake_post)
    resp = asyncio.run(p1.chat([{"role": "user", "content": "Hello"}]))
    assert resp.used_fallback is True
    assert called_models.count(settings.openrouter_model) == 1
    reset_llm_provider()
