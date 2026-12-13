from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "claimai_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "claimai_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0),
)

LLM_REQUESTS_TOTAL = Counter(
    "claimai_llm_requests_total",
    "Total LLM requests",
    ["provider", "model", "status"],
)

LLM_TOKENS_TOTAL = Counter(
    "claimai_llm_tokens_total",
    "Total LLM tokens consumed",
    ["provider", "model", "token_type"],
)

CACHE_OPERATIONS_TOTAL = Counter(
    "claimai_cache_operations_total",
    "Cache hits and misses",
    ["namespace", "outcome"],
)

OCR_DURATION_SECONDS = Histogram(
    "claimai_ocr_duration_seconds",
    "OCR processing duration in seconds",
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)

RETRIEVAL_DURATION_SECONDS = Histogram(
    "claimai_retrieval_duration_seconds",
    "RAG retrieval duration in seconds",
    ["mode"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)


def get_prometheus_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
