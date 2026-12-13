# ClaimAI — AI-Powered Health Insurance Claim Intelligence & Reimbursement Platform

> **Advisory Disclaimer**: ClaimAI provides evidence-backed insurance claim advisory assessments, deterministic INR reimbursement calculations, and document intelligence. It is **not** an insurer, Third-Party Administrator (TPA), medical professional, or final claim approval authority.

---

## 1. Quick Start (Windows 10/11 + PowerShell)

### Prerequisites
- **Python 3.11+** (verified on Python 3.13.15)
- **Node.js 20+** and **npm** (verified on Node v26.7.0)
- **OpenRouter API Key** (free tier supported via `OPENROUTER_API_KEY` in `.env`)
- **Database**:
  - Production-equivalent local setup: **PostgreSQL 16+ with `pgvector`**
  - Immediate zero-install local fallback: **SQLite** (`DATABASE_URL=sqlite:///d:/Claim/data/claimai_local.db`)
- **Optional Local Services**:
  - **Redis** (WSL2 Redis or Memurai for Windows) for Celery background workers & Beat scheduler
  - **Tesseract OCR** for scanned image/PDF OCR

### Run Locally
1. **Check environment & setup**:
   ```powershell
   .\scripts\setup.ps1 -InstallDev
   ```
2. **Configure `.env`**:
   Edit `.env` and set `OPENROUTER_API_KEY` and `JWT_SECRET`.
3. **Start Backend (`127.0.0.1:8001`) and Frontend (`http://localhost:5173`)**:
   ```powershell
   .\scripts\start_backend.ps1
   # In a second terminal:
   .\scripts\start_frontend.ps1
   ```
   *(Note: Port `8001` is used by default because port `8000` is reserved by WinNAT/Hyper-V on many Windows 10/11 systems; `frontend/vite.config.ts` proxies `/api` directly to `http://127.0.0.1:8001`.)*

4. **Optional — Start Celery Worker & Scheduler (when Redis is running)**:
   ```powershell
   .\scripts\start_worker.ps1
   .\scripts\start_scheduler.ps1
   ```

---

## 2. Core Capabilities

1. **Insurance Policy Intelligence**: Uploads PDF schedules/wordings, extracts Indian health insurance terms (Sum Insured, Co-payment, Deductible, Room Rent caps, Pre/Post hospitalization windows, OPD, Daycare, Exclusions, Waiting Periods) with page provenance and explicit `unknown` flags for missing terms.
2. **Advanced Document Intelligence**: Validates magic bytes & size limits, SHA-256 deduplication, PyMuPDF + `pdfplumber` + OpenCV + Tesseract OCR pipeline, structured field extraction, and human-verified field editing with audit trails.
3. **3-Mode Hybrid RAG**: Supports `dense`, `hybrid` (Reciprocal Rank Fusion), and `hybrid_rerank` strictly isolated per `user_id`, with prompt-injection defenses.
4. **Stateful LangGraph Claim Workflow**: Orchestrates validation, anomaly detection, policy retrieval, deterministic calculation, readiness scoring, LLM synthesis, and citation verification.
5. **Deterministic INR Reimbursement Engine**: Pure Python `Decimal` rules engine (never delegates arithmetic to an LLM).
6. **Explainable Readiness Score (0–100) & Rejection Risk Indicators**.
7. **Hybrid Billing Anomaly Detection**: Deterministic rules + `IsolationForest` outlier & fuzzy invoice matching.
8. **AI Appeal Assistant, Policy Comparison & Streaming Conversational Assistant**.

---

## 3. Useful Scripts

| Script | Purpose |
|---|---|
| `.\scripts\check_environment.ps1` | Inspect installed runtimes, services, `.env`, and ports |
| `.\scripts\setup.ps1` | Create `.venv`, install Python & npm dependencies |
| `.\scripts\migrate.ps1` | Run Alembic database migrations (`alembic upgrade head`) |
| `.\scripts\seed_demo_data.ps1` | Provision dedicated `reviewer@claimai.in` and `admin@claimai.in` staff accounts |
| `.\scripts\run_tests.ps1` | Execute unit, integration, and security test suites with coverage |
| `.\scripts\start_backend.ps1` | Start FastAPI backend on `http://127.0.0.1:8001` |
| `.\scripts\start_frontend.ps1` | Start Vite React frontend on `http://localhost:5173` |
| `.\scripts\start_worker.ps1` | Start Windows-compatible Celery worker (`--pool=solo`) |
| `.\scripts\start_scheduler.ps1` | Start Celery Beat deadline scheduler |
| `.\scripts\health_check.ps1` | Probe `/api/v1/health/live` and `/api/v1/health/ready` |
