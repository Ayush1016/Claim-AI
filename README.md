![alt text](image.png)# ClaimAI — AI-Powered Health Insurance Claim Intelligence & Reimbursement Platform

> **Advisory Disclaimer**: ClaimAI provides evidence-backed health insurance claim assessments, deterministic INR reimbursement calculations, and document intelligence. It is **not** an insurer, Third-Party Administrator (TPA), medical professional, or final claim approval authority.

---

## 1. Live AWS Demo

- **Deployed URL**: https://15.206.28.71
- **Note**: The demo runs on an Amazon EC2 instance with a dynamic public IPv4 address. The public IP may change after an EC2 stop/start cycle, and the live URL will be offline whenever the instance is stopped to save compute costs.

---

## 2. Architecture & Active Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts (built into static assets and served directly by FastAPI in Docker, or via Vite during local development).
- **Backend & Async Processing**: FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, `structlog`, Prometheus metrics (`/api/v1/metrics`), in-process background worker pool, and periodic deadline notifier.
- **Database & Vector Search**: PostgreSQL 16 + `pgvector` (`vector(384)`).
- **AI, RAG & Document Intelligence**:
  - **OpenRouter LLM Integration**: Configurable primary and fallback models (`nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`) with automatic model cooldown/fallback, circuit breaker, daily request budget guard, and pre-LLM PII redaction (Aadhaar, PAN, phone, email, DOB).
  - **Embeddings & Retrieval**: Lightweight 384-d ONNX Runtime embeddings (`all-MiniLM-L6-v2` via `onnxruntime` + `tokenizers`) supporting Dense, Hybrid (Reciprocal Rank Fusion), and Hybrid + Rerank retrieval.
  - **Document & OCR Pipeline**: PyMuPDF, `pdfplumber`, OpenCV (`headless`), local ONNX **RapidOCR**, and Tesseract fallback.
  - **Agentic & Deterministic Engines**: Stateful 7-node LangGraph claim workflow, pure-Python `Decimal` reimbursement calculator, and deterministic + `IsolationForest` billing anomaly detection.

### AWS Deployment Architecture

```text
User Browser
    │
    ▼  HTTPS (TLS termination)
Caddy Reverse Proxy (EC2)
    │
    ▼  HTTP (:8001)
ClaimAI Backend Container (ECR → EC2)
  ├── FastAPI REST API + Static React SPA
  ├── ONNX Runtime (384-d Embeddings) + RapidOCR
  └── LangGraph Workflow + In-Process Worker
    │
    ├──────────────────────────┐
    ▼                          ▼
PostgreSQL 16 + pgvector    OpenRouter API
(Docker Volume on EC2)      (External Free-Tier LLM)
```

- **Container Registry**: Amazon ECR (`ap-south-1`) stores the single `1.37 GB` application Docker image (`claimai-backend`).
- **Compute**: Amazon EC2 hosts the two-container stack (`claimai-backend` + `claimai-postgres`) via Docker Compose with persistent volumes for PostgreSQL data, uploaded documents, and cached models.
- **HTTPS**: Caddy runs on the EC2 host as a reverse proxy in front of FastAPI (`8001`), providing HTTPS access at `https://15.206.28.71`.

---

## 3. Quick Start (Local Docker Compose — Recommended)

1. Copy `.env.example` to `.env` and set `OPENROUTER_API_KEY` and `JWT_SECRET`.
2. Build and start the two-container stack (`postgres` + `backend`):
   ```powershell
   docker compose up -d --build
   ```
3. Open:
   - **Web App**: http://localhost:5173
   - **OpenAPI Docs**: http://localhost:8001/docs
   - **Readiness Probe**: http://localhost:8001/api/v1/health/ready

---

## 4. Local Development & Testing

```powershell
# Install Python (.venv) and frontend dependencies
.\scripts\setup.ps1 -InstallDev

# Seed staff accounts (admin@claimai.in / reviewer@claimai.in)
.\.venv\Scripts\python.exe .\scripts\seed_staff_accounts.py

# Run unit, integration, and security test suites
.\scripts\run_tests.ps1

# Run full-site Playwright browser E2E suite against running stack
.\.venv\Scripts\python.exe .\tests\e2e\test_playwright_full_site.py http://localhost:5173
```

---

## 5. Verified Engineering Metrics

All metrics below were measured directly against the Dockerized ClaimAI stack using synthetic fixtures (`tests/fixtures/synthetic/`) and mocked LLM inference (`X-Benchmark-Mode: mode_a`) for Locust load tiers. Full reports are available in [FINAL_TEST_REPORT.md](reports/FINAL_TEST_REPORT.md) and [RESUME_METRICS_REPORT.md](RESUME_METRICS_REPORT.md).

### Docker & Runtime Optimization
| Metric | Pre-Optimization | Current Stack | Improvement |
|---|---:|---:|---:|
| Running Containers | 7 (6 running) | **2 (2 running)** | **−5 services** |
| Application Image Size | `3.62 GB` | **`1.37 GB`** | **−62.2% (−2.25 GB)** |
| Post-Startup Stack RAM | `1,736.3 MiB` | **`435.2 MiB`** | **−74.9%** |
| Peak Load-Test Stack RAM (20 Users) | `1,779.7 MiB` | **`677.0 MiB`** (`595.2` + `87.1`) | **−62.0%** |
| ONNX vs. PyTorch Cosine Parity | Baseline | **`1.0000`** | **Exact 384-d parity** |

### Testing, OCR, RAG & Security
| Suite | Scope | Measured Result |
|---|---|---:|
| **Pytest Regression** | `tests/unit` + `tests/security` + `tests/integration` | **21 / 21 passed** (`3.96 s`), **80%** coverage |
| **Playwright E2E** | Full-site Chrome headless (`test_playwright_full_site.py`) | **18 / 18 sections passed** (`0` console/page/API errors) |
| **OCR & Extraction** | 2 policies (39 terms) + 12 docs (74 fields) | **100.0%** doc classification (`12/12`), **100.0%** policy terms (`39/39`), **98.65%** exact fields (`73/74`) |
| **Ingest Latency** | Native PDF vs. Scanned RapidOCR | Native PDF P50 **`89.8 ms`**, RapidOCR mean **`2,918.7 ms`** |
| **32-Case RAG Eval** | `hybrid_rerank` (`pgvector` + ONNX 384-d) | **96.15%** Recall@1, **100.0%** Recall@3/5, **0.9808** MRR, **100.0%** page citations |
| **RAG Retrieval Latency** | Uncached PostgreSQL `pgvector` queries | P50 **`6.37 ms`**, P95 **`11.36 ms`** |
| **Security Audit** | SQLi, XSS+headers, 11 IDOR probes, traversal, JWT, CORS, 4 injections | **100.0% passed** (`11/11` IDOR `403`, `4/4` prompt injections `400`) |

### Locust Load Benchmarks (Synthetic Data, Mocked LLM, 20s Tiers)
| Concurrent Users | Requests | Throughput | P50 Latency | P95 Latency | Error Rate | Peak Total RAM |
|---:|---:|---:|---:|---:|---:|---:|
| **1** | 168 | 8.83 RPS | 14.0 ms | 52.0 ms | **0.0%** | 629.3 MiB |
| **5** | 854 | 43.35 RPS | 15.0 ms | 59.0 ms | **0.0%** | 640.6 MiB |
| **10** | 1,594 | 81.10 RPS | 19.0 ms | 95.0 ms | **0.0%** | 661.9 MiB |
| **20** | 1,721 | 87.37 RPS | 98.0 ms | 410.0 ms | **0.0%** | 677.0 MiB |
