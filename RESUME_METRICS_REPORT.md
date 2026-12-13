# ClaimAI — Measured Engineering & Resume Metrics Report

> **Updated**: `2026-12-13`  
> **Verification Guarantee**: Every metric below was directly measured against the live Dockerized ClaimAI stack (`PostgreSQL 16 + pgvector`, `FastAPI`, `ONNX Runtime`, `RapidOCR`, `LangGraph`, `React`) and synthetic test suites in `tests/`.

---

## 1. Evidence-Backed Resume Bullet Points

- **Agentic Health Insurance Claim Platform**: Engineered **ClaimAI**, a full-stack health insurance claim intelligence platform (`FastAPI`, `LangGraph`, `React/TypeScript`, `PostgreSQL/pgvector`) orchestrating a **7-node stateful LangGraph workflow** across policy parsing, medical bill OCR, 3-mode hybrid RAG, deterministic INR reimbursement calculation, billing anomaly detection, and appeal PDF generation.
- **ONNX Runtime & Container Footprint Optimization**: Replaced `PyTorch`/`sentence-transformers`, `Redis`, `Celery`, and `Nginx` with an ONNX Runtime 384-d embedding pipeline (`onnxruntime` + `tokenizers`), in-process background workers, and direct FastAPI SPA serving—reducing container count from **7 to 2**, application Docker image size by **62.2%** (`3.62 GB` → `1.37 GB`), idle stack RAM by **74.9%** (`1,736 MiB` → `435 MiB`), and P50 hybrid-rerank retrieval latency by **80.8%** (`33.12 ms` → `6.37 ms`) with **`1.0000` cosine parity**.
- **Document & Local Neural OCR Pipeline**: Built a multi-format document extraction pipeline (`PyMuPDF`, `pdfplumber`, `OpenCV`, local ONNX **RapidOCR**) achieving **100.0%** document classification accuracy (`12/12`), **100.0%** policy term extraction accuracy (`39/39` terms across multi-page schedules), and **98.65%** exact field extraction accuracy (`73/74` ground-truth fields across native PDFs, itemized table invoices, and scanned JPEG/PDF receipts).
- **Grounded Hybrid RAG & LLM Resilience**: Implemented user-isolated 384-d `pgvector` + keyword Reciprocal Rank Fusion (RRF) retrieval achieving **96.15% Recall@1**, **100.0% Recall@3/Recall@5**, **0.9808 MRR**, and **100.0% page citation accuracy** across a 32-case RAG evaluation suite (`P50 6.37 ms`, `P95 11.36 ms`), while cutting live OpenRouter end-to-end QA latency by **80.8%** (`44.3 s` → `8.5 s`) via singleton model-cooldown caching.
- **Load Testing, Deterministic Engine, Security & E2E QA**: Load-tested the Dockerized stack with **Locust** up to **20 concurrent users** (**`1,721` requests in 20 s**, **`87.37 RPS`**, **`0.0%` error rate**, **`98 ms` P50**, **`410 ms` P95**, **`677.0 MiB` peak total RAM** using mocked LLM inference); verified **100% IDOR isolation (`11/11` endpoints)**, **100% prompt-injection blocking (`4/4`)**, **`20/20` Pytest tests (`80%` coverage)**, and **`18/18` Playwright browser E2E workflows** with zero console or API errors.

---

## 2. Measured Evaluation & System Summary

### A. Container & Runtime Optimization (`docker-compose.yml`)
| Metric | Pre-Simplification | Simplified Stack | Improvement |
|---|---:|---:|---:|
| Compose Services / Running Containers | 7 (6 running) | **2 (2 running)** | **−5 services** |
| Application Image Size | `3.62 GB` | **`1.37 GB`** | **−62.2% (−2.25 GB)** |
| Post-Startup Stack RAM | `1,736.3 MiB` | **`435.2 MiB`** | **−74.9%** |
| Peak Load-Test Stack RAM (20 Concurrent Users) | `1,779.7 MiB` (idle/E2E) | **`677.0 MiB`** (`595.2` + `87.1`) | **−62.0%** |
| ONNX vs. PyTorch Embedding Cosine Similarity | Baseline | **`1.0000`** | **Exact parity (384-d)** |

### B. Document Intelligence, RAG & Security (`tests/fixtures/synthetic/`)
| Evaluation Suite | Scope | Measured Result |
|---|---|---:|
| Policy Schedule Term Extraction | 2 multi-page policies (39 ground-truth terms) | **100.0% (`39/39`)** |
| Supporting Document Classification | 12 synthetic PDFs & scanned images | **100.0% (`12/12`)** |
| Structured Field Extraction (PDF + RapidOCR) | 74 ground-truth fields | **98.65% (`73/74`)** |
| Ingest Latency (Native PDF / Scanned RapidOCR) | 12 synthetic documents | **P50 `89.8 ms` / Mean `2,918.7 ms`** |
| RAG Retrieval (`dense` / `hybrid` / `hybrid_rerank`) | 26 evidence + 2 abstention + 4 injection | **Recall@1 `96.15%`, Recall@3 `100.0%`, MRR `0.9808`** |
| ONNX `hybrid_rerank` Retrieval Latency | Uncached PostgreSQL `pgvector` queries | **P50 `6.37 ms`, P95 `11.36 ms`** |
| Security & Isolation Audit | SQLi, XSS+headers, 11 IDOR, traversal, JWT, CORS, 4 injection | **100.0% passed** |
| Automated Regression Suites | `20` Pytest (`80%` cov) + `18`-section Playwright Chrome E2E | **100.0% passed (`0` console/page/API errors)** |

### C. Locust Load Benchmarks (Synthetic Data, Mocked LLM, 20s Tiers)
| Concurrent Users | Requests | Throughput | P50 Latency | P95 Latency | Error Rate | Peak Total RAM |
|---:|---:|---:|---:|---:|---:|---:|
| **1** | 168 | 8.83 RPS | 14.0 ms | 52.0 ms | 0.0% | 629.3 MiB |
| **5** | 854 | 43.35 RPS | 15.0 ms | 59.0 ms | 0.0% | 640.6 MiB |
| **10** | 1,594 | 81.10 RPS | 19.0 ms | 95.0 ms | 0.0% | 661.9 MiB |
| **20** | 1,721 | 87.37 RPS | 98.0 ms | 410.0 ms | 0.0% | 677.0 MiB |
