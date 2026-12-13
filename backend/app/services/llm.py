from __future__ import annotations

import asyncio
import json
import random
import re
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.logging import get_logger, mock_llm_ctx
from app.core.metrics import LLM_REQUESTS_TOTAL, LLM_TOKENS_TOTAL
from app.core.redaction import redact_pii

logger = get_logger("claimai.llm")

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    used_fallback: bool = False


@dataclass
class ModelCapabilities:
    model_id: str
    supports_tools: bool = False
    supports_vision: bool = False
    supports_json_mode: bool = False


class CircuitBreaker:
    """Thread/async-safe circuit breaker for external LLM calls."""

    def __init__(self, failure_threshold: int = 5, reset_timeout_seconds: int = 60) -> None:
        self.failure_threshold = failure_threshold
        self.reset_timeout_seconds = reset_timeout_seconds
        self.failures = 0
        self.opened_at: float | None = None

    def allow_request(self) -> bool:
        if self.opened_at is None:
            return True
        if (time.monotonic() - self.opened_at) >= self.reset_timeout_seconds:
            return True
        return False

    def record_success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = time.monotonic()


class DailyBudgetTracker:
    """Tracks daily LLM request count to respect free-tier API budgets."""

    def __init__(self) -> None:
        self._day: date = date.today()
        self._count: int = 0

    def check_and_increment(self, limit: int) -> bool:
        today = date.today()
        if today != self._day:
            self._day = today
            self._count = 0
        if limit > 0 and self._count >= limit:
            return False
        self._count += 1
        return True

    @property
    def current_count(self) -> int:
        if date.today() != self._day:
            return 0
        return self._count


class BaseLLMProvider(ABC):
    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        """Send a chat completion request."""

    @abstractmethod
    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> AsyncIterator[str]:
        """Stream response chunks."""


class MockLLMProvider(BaseLLMProvider):
    """Deterministic mock provider for automated tests."""

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = str(m.get("content", ""))
                break

        if "json" in last_user.lower() or "schema" in last_user.lower():
            content = json.dumps(
                {
                    "status": "ok",
                    "summary": "Mocked evidence-backed assessment.",
                    "confidence": 0.85,
                    "missing_information": [],
                }
            )
        else:
            content = (
                "Based on the retrieved policy clauses, please verify room rent limits, "
                "waiting periods, and submit all itemized bills and discharge summary. "
                "[Mock LLM Response - Not an insurer approval]"
            )
        return LLMResponse(
            content=content,
            model=model or "mock-llm-v1",
            provider="mock",
            prompt_tokens=max(10, len(last_user) // 4),
            completion_tokens=max(10, len(content) // 4),
            total_tokens=max(20, (len(last_user) + len(content)) // 4),
            latency_ms=5,
        )

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> AsyncIterator[str]:
        resp = await self.chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)
        for word in resp.content.split(" "):
            yield word + " "
            await asyncio.sleep(0)


class OpenRouterLLMProvider(BaseLLMProvider):
    """OpenRouter client with retries, fallbacks, concurrency & budget limits."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.circuit_breaker = CircuitBreaker()
        self.budget = DailyBudgetTracker()
        self._semaphore = threading.BoundedSemaphore(max(1, self.settings.llm_max_concurrent_requests))
        self._capabilities_cache: dict[str, ModelCapabilities] = {}
        self._model_cooldown_until: dict[str, float] = {}

    def _prepare_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.settings.privacy_redact_before_llm:
            return messages
        cleaned: list[dict[str, Any]] = []
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, str):
                red = redact_pii(content)
                cleaned.append({**msg, "content": red.redacted_text})
            else:
                cleaned.append(msg)
        return cleaned

    async def detect_capabilities(self, model_id: str) -> ModelCapabilities:
        if model_id in self._capabilities_cache:
            return self._capabilities_cache[model_id]
        caps = ModelCapabilities(model_id=model_id)
        if not self.settings.openrouter_api_key:
            return caps
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{self.settings.openrouter_base_url}/models",
                    headers={"Authorization": f"Bearer {self.settings.openrouter_api_key}"},
                )
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    for item in data:
                        if item.get("id") == model_id:
                            supported = item.get("supported_parameters", []) or []
                            arch = item.get("architecture", {}) or {}
                            caps.supports_tools = "tools" in supported
                            caps.supports_json_mode = "response_format" in supported
                            caps.supports_vision = "image" in str(arch.get("modality", "")).lower()
                            break
        except Exception as exc:
            logger.warning("openrouter_capability_check_failed", error=str(exc))
        self._capabilities_cache[model_id] = caps
        return caps

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        if not self.settings.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")
        if not self.circuit_breaker.allow_request():
            raise RuntimeError("LLM circuit breaker is OPEN due to repeated failures")
        if not self.budget.check_and_increment(self.settings.llm_daily_request_budget):
            raise RuntimeError("Daily LLM request budget exhausted")

        prepared_messages = self._prepare_messages(messages)
        primary = model or self.settings.openrouter_model
        models_to_try = [primary] + [
            m for m in self.settings.fallback_model_list if m != primary
        ]
        if model is None and "openrouter/free" not in models_to_try:
            models_to_try.append("openrouter/free")

        effective_max_tokens = min(max(max_tokens, 2048), 4096)

        def _extract_choice_text(msg_obj: dict[str, Any]) -> str:
            raw_content = msg_obj.get("content")
            if isinstance(raw_content, str):
                return raw_content.strip()
            if isinstance(raw_content, list):
                parts = [
                    str(part.get("text", ""))
                    for part in raw_content
                    if isinstance(part, dict) and part.get("type") in (None, "text", "output_text")
                ]
                return "".join(parts).strip()
            return ""

        async def _post_completion(candidate: str, include_reasoning_ctrl: bool = True) -> httpx.Response:
            payload: dict[str, Any] = {
                "model": candidate,
                "messages": prepared_messages,
                "temperature": temperature,
                "max_tokens": effective_max_tokens,
            }
            if include_reasoning_ctrl:
                payload["reasoning"] = {"enabled": False}
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
                return await client.post(
                    f"{self.settings.openrouter_base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.settings.openrouter_api_key}",
                        "HTTP-Referer": "http://localhost:5173",
                        "X-Title": "ClaimAI",
                    },
                    json=payload,
                )

        last_error: Exception | None = None
        await asyncio.to_thread(self._semaphore.acquire)
        try:
            for idx, candidate_model in enumerate(models_to_try):
                if time.monotonic() < self._model_cooldown_until.get(candidate_model, 0.0):
                    continue
                for attempt in range(self.settings.llm_max_retries):
                    start = time.perf_counter()
                    try:
                        resp = await asyncio.wait_for(
                            _post_completion(candidate_model, include_reasoning_ctrl=True),
                            timeout=float(self.settings.llm_timeout_seconds) + 2.0,
                        )
                        if resp.status_code == 400:
                            # Some non-reasoning models reject the `reasoning` field with HTTP 400; retry once without it.
                            resp = await asyncio.wait_for(
                                _post_completion(candidate_model, include_reasoning_ctrl=False),
                                timeout=float(self.settings.llm_timeout_seconds) + 2.0,
                            )
                        if resp.status_code == 429:
                            self._model_cooldown_until[candidate_model] = time.monotonic() + 60.0
                            LLM_REQUESTS_TOTAL.labels("openrouter", candidate_model, "rate_limited").inc()
                            logger.warning("openrouter_rate_limited_switching_fallback", model=candidate_model)
                            last_error = RuntimeError(f"HTTP 429 on {candidate_model}")
                            break
                        if resp.status_code in (400, 404):
                            self._model_cooldown_until[candidate_model] = time.monotonic() + 3600.0
                            LLM_REQUESTS_TOTAL.labels("openrouter", candidate_model, "unavailable").inc()
                            logger.warning(
                                "openrouter_model_unavailable_switching_fallback",
                                model=candidate_model,
                                status_code=resp.status_code,
                            )
                            last_error = RuntimeError(f"HTTP {resp.status_code} on {candidate_model}")
                            break
                        if resp.status_code in (401, 403):
                            LLM_REQUESTS_TOTAL.labels("openrouter", candidate_model, "auth_error").inc()
                            raise RuntimeError(f"OpenRouter authentication error (HTTP {resp.status_code})")
                        if resp.status_code >= 500:
                            raise httpx.HTTPStatusError(
                                f"HTTP {resp.status_code}", request=resp.request, response=resp
                            )
                        resp.raise_for_status()
                        data = resp.json()
                        choice_obj = (data.get("choices") or [{}])[0]
                        finish_reason = choice_obj.get("finish_reason")
                        msg_obj = choice_obj.get("message") or {}
                        choice = _extract_choice_text(msg_obj)
                        usage = data.get("usage", {})
                        p_tok = int(usage.get("prompt_tokens", 0))
                        c_tok = int(usage.get("completion_tokens", 0))
                        t_tok = int(usage.get("total_tokens", p_tok + c_tok))
                        r_tok = int(((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0)
                        reasoning_len = len(str(msg_obj.get("reasoning") or msg_obj.get("reasoning_content") or ""))

                        if not choice:
                            self._model_cooldown_until[candidate_model] = time.monotonic() + 120.0
                            LLM_REQUESTS_TOTAL.labels("openrouter", candidate_model, "empty_content").inc()
                            logger.warning(
                                "openrouter_empty_content",
                                model=candidate_model,
                                finish_reason=finish_reason,
                                prompt_tokens=p_tok,
                                completion_tokens=c_tok,
                                reasoning_tokens=r_tok,
                                reasoning_len=reasoning_len,
                            )
                            last_error = RuntimeError(
                                f"Empty content from {candidate_model} (finish_reason={finish_reason}, reasoning_tokens={r_tok})"
                            )
                            break
                        latency_ms = int((time.perf_counter() - start) * 1000)

                        self.circuit_breaker.record_success()
                        LLM_REQUESTS_TOTAL.labels("openrouter", candidate_model, "success").inc()
                        LLM_TOKENS_TOTAL.labels("openrouter", candidate_model, "prompt").inc(p_tok)
                        LLM_TOKENS_TOTAL.labels("openrouter", candidate_model, "completion").inc(c_tok)
                        logger.info(
                            "openrouter_response_ok",
                            model=candidate_model,
                            used_fallback=(idx > 0),
                            finish_reason=finish_reason,
                            latency_ms=latency_ms,
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            reasoning_tokens=r_tok,
                            content_len=len(choice),
                        )

                        return LLMResponse(
                            content=choice,
                            model=candidate_model,
                            provider="openrouter",
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            total_tokens=t_tok,
                            latency_ms=latency_ms,
                            used_fallback=(idx > 0),
                        )
                    except Exception as exc:
                        last_error = exc
                        LLM_REQUESTS_TOTAL.labels("openrouter", candidate_model, "error").inc()
                        if "OpenRouter authentication error" in str(exc):
                            self.circuit_breaker.record_failure()
                            raise
                        if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
                            self._model_cooldown_until[candidate_model] = time.monotonic() + 120.0
                            logger.warning("openrouter_timeout_switching_fallback", model=candidate_model)
                            break
                        backoff = (2**attempt) + random.uniform(0.05, 0.5)
                        logger.warning(
                            "openrouter_retry",
                            model=candidate_model,
                            attempt=attempt + 1,
                            backoff_s=round(backoff, 2),
                            error=str(exc),
                        )
                        await asyncio.sleep(backoff)
        finally:
            self._semaphore.release()

        self.circuit_breaker.record_failure()
        raise RuntimeError(f"All OpenRouter models failed: {last_error}")

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> AsyncIterator[str]:
        resp = await self.chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)
        for token in resp.content.split(" "):
            yield token + " "
            await asyncio.sleep(0)


_openrouter_singleton: OpenRouterLLMProvider | None = None
_mock_singleton: MockLLMProvider | None = None


def reset_llm_provider() -> None:
    """Reset cached singleton LLM provider state (for isolated unit tests)."""
    global _openrouter_singleton, _mock_singleton
    _openrouter_singleton = None
    _mock_singleton = None


def get_llm_provider() -> BaseLLMProvider:
    global _openrouter_singleton, _mock_singleton
    settings = get_settings()
    if settings.enable_mock_llm or settings.llm_provider == "mock" or mock_llm_ctx.get():
        if _mock_singleton is None:
            _mock_singleton = MockLLMProvider()
        return _mock_singleton
    if _openrouter_singleton is None:
        _openrouter_singleton = OpenRouterLLMProvider()
    return _openrouter_singleton


async def generate_structured_output(
    provider: BaseLLMProvider,
    messages: list[dict[str, Any]],
    schema: type[T],
    *,
    model: str | None = None,
) -> tuple[T | None, LLMResponse, str | None]:
    """Request JSON output and validate against Pydantic v2 schema, with regex extraction fallback."""
    schema_hint = (
        f"\nRespond ONLY with valid JSON matching this schema: "
        f"{json.dumps(schema.model_json_schema())}"
    )
    augmented = list(messages)
    if augmented:
        augmented[-1] = {**augmented[-1], "content": str(augmented[-1]["content"]) + schema_hint}

    resp = await provider.chat(augmented, model=model, temperature=0.0)
    raw = resp.content.strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    candidate = match.group(0) if match else raw
    try:
        parsed = schema.model_validate_json(candidate)
        return parsed, resp, None
    except ValidationError as exc:
        return None, resp, str(exc)
