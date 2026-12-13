# ClaimAI — Final Verification & Load Test Report

> **Date**: `2026-12-13`  
> **Target**: Simplified Dockerized ClaimAI (`claimai-backend` + `claimai-postgres`, ONNX 384-d embeddings, RapidOCR, FastAPI SPA, in-process background worker) at `http://127.0.0.1:5173`  
> **Conditions**: Synthetic test fixtures (`tests/fixtures/synthetic/`) and mocked LLM responses (`X-Benchmark-Mode: mode_a`) for Locust load tiers.

---

## 1. Test Suite Summary

| Suite | Scope | Result | Key Metrics |
|---|---|---:|---|
| **Pytest Regression** | `unit` + `security` + `integration` (`tests/`) | **20 / 20 passed** (`13.15 s`) | **80%** statement coverage (`3,474` statements) |
| **OCR & Extraction** | 2 policies + 12 valid docs + 2 negative files | **100% / 98.65%** | Policy terms: `39/39` (`100%`), Doc types: `12/12` (`100%`), Fields: `73/74` (`98.65%`), Native PDF P50 `89.8 ms`, RapidOCR mean `2,918.7 ms` |
| **32-Case RAG Eval** | 26 evidence + 2 abstention + 4 injection (`pgvector` + ONNX) | **100% Recall@3** | `hybrid_rerank`: Recall@1 `96.15%`, Recall@3/5 `100.0%`, MRR `0.9808`, Page citation `100.0%`, P50 `6.37 ms`, P95 `11.36 ms` |
| **Security Audit** | SQLi, XSS+headers, 11 IDOR probes, traversal, JWT forgery, CORS, injection | **100% passed** | `11/11` IDOR blocked (`403`), `4/4` prompt injections blocked (`400`), `nosniff`/`DENY` headers verified |
| **Playwright E2E** | `tests/e2e/test_playwright_full_site.py` (Chrome headless) | **18 / 18 sections passed** | `0` console errors, `0` page errors, `0` API failures |

---

## 2. Locust Load Test Results (Synthetic Data + Mocked LLM, 20s per tier)

| Concurrent Users | Total Requests | Throughput (RPS) | P50 Latency | P95 Latency | Error Rate | Peak Backend RAM | Peak Postgres RAM | Peak Total RAM |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | 168 | 8.83 | 14.0 ms | 52.0 ms | **0.0%** | 586.4 MiB | 43.0 MiB | **629.3 MiB** |
| **5** | 854 | 43.35 | 15.0 ms | 59.0 ms | **0.0%** | 587.2 MiB | 53.5 MiB | **640.6 MiB** |
| **10** | 1,594 | 81.10 | 19.0 ms | 95.0 ms | **0.0%** | 590.2 MiB | 71.9 MiB | **661.9 MiB** |
| **20** | 1,721 | 87.37 | 98.0 ms | 410.0 ms | **0.0%** | 595.2 MiB | 87.1 MiB | **677.0 MiB** |

### Per-Endpoint Highlights at 20 Concurrent Users (`0` failures across `1,721` requests)
- `GET /api/v1/dashboard/summary`: `392` reqs, `19.90 RPS`, P50 `97 ms`, P95 `240 ms`
- `GET /api/v1/policies`: `294` reqs, `14.92 RPS`, P50 `93 ms`, P95 `270 ms`
- `GET /api/v1/claims`: `290` reqs, `14.72 RPS`, P50 `83 ms`, P95 `200 ms`
- `POST /api/v1/chat/conversations/{id}/ask` (ONNX RAG + MockLLM): `178` reqs, `9.04 RPS`, P50 `99 ms`, P95 `240 ms`
- `POST /api/v1/claims/assess` (LangGraph + MockLLM): `103` reqs, `5.23 RPS`, P50 `250 ms`, P95 `560 ms`

---

## 3. Fixes Applied During Verification
- **Docker Bridge Rate-Limit & Benchmark Header Support** ([deps.py](file:///d:/Claim/backend/app/api/deps.py), [main.py](file:///d:/Claim/backend/app/main.py), [llm.py](file:///d:/Claim/backend/app/services/llm.py)): Updated `_is_local_or_private()` to recognize Docker bridge IPs alongside loopback for `X-Benchmark-Mode: mode_a`, keyed sliding-window rate limits per bearer token/client IP, and wired per-request `mock_llm_ctx` `ContextVar` so load tests run with mocked LLM inference without mutating `.env`.
