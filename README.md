# ClaimAI — AI-Powered Health Insurance Claim Intelligence & Reimbursement Platform

> **Advisory Disclaimer**: ClaimAI provides evidence-backed health insurance claim assessments, deterministic INR reimbursement calculations, and document intelligence. It is **not** an insurer, Third-Party Administrator (TPA), medical professional, or final claim approval authority.

## 1. Architecture & Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts (served directly by FastAPI in Docker or via Vite in local dev).
- **Backend**: FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, `structlog`, Prometheus metrics (`/api/v1/metrics`), in-process background worker pool + periodic deadline notifier.
- **Database & Vector Search**: PostgreSQL 16 + `pgvector` (`vector(384)`).
- **AI, RAG & Document Intelligence**:
  - OpenRouter free-tier LLM integration with automatic model cooldown/fallback, circuit breaker, daily budget guard, and pre-LLM PII redaction (Aadhaar, PAN, phone, email, DOB).
  - Lightweight 384-d ONNX Runtime embeddings (`all-MiniLM-L6-v2` via `onnxruntime` + `tokenizers`) with Dense, Hybrid (RRF), and Hybrid + Rerank retrieval.
  - PyMuPDF, `pdfplumber`, OpenCV (`headless`), local ONNX RapidOCR, and Tesseract fallback.
  - Stateful 7-node LangGraph claim workflow + pure-Python `Decimal` reimbursement engine + deterministic & `IsolationForest` billing anomaly detection.

## 2. Quick Start (Docker Compose — Recommended)

1. Copy `.env.example` to `.env` and set `OPENROUTER_API_KEY` and `JWT_SECRET`.
2. Build and start the two-container stack (`postgres` + `backend`):
   ```powershell
   docker compose up -d --build
   ```
3. Open:
   - **Web App**: http://localhost:5173
   - **OpenAPI Docs**: http://localhost:8001/docs
   - **Readiness Probe**: http://localhost:8001/api/v1/health/ready

## 3. Local Development & Testing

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
