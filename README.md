# ClaimAI

**AI-Powered Health Insurance Claim Intelligence and Reimbursement Platform**

ClaimAI helps policyholders, reviewers, and administrators analyze health insurance policies, extract medical bills and diagnostic reports, calculate deterministic INR reimbursements, detect billing anomalies, and ask policy-grounded questions with page-level citations.

![ClaimAI Application](image.png)

> **Advisory Disclaimer**: ClaimAI provides evidence-backed advisory assessments and deterministic reimbursement estimates. It is **not** an insurer, Third-Party Administrator (TPA), medical professional, or final claim approval authority.

---

## Live Deployment

- **Web Application**: http://98.84.40.45
- **HTTPS Endpoint**: https://98.84.40.45 *(uses a self-signed certificate for the bare EC2 IPv4 address; browsers will show a certificate warning until a custom domain is attached)*
- **API Documentation (Swagger)**: http://98.84.40.45/docs
- **Health / Readiness**: http://98.84.40.45/api/v1/health/ready
- **GitHub Repository**: https://github.com/Ayush1016/Claim-AI

*(The live demo runs on an Amazon EC2 instance in `us-east-1`. Its public IP may change after an instance stop/start cycle, and the URL will be offline when the instance is stopped.)*

---

## Key Features

- **Policy Intelligence**: Parses multi-page health insurance PDFs to extract sum insured, room rent limits, co-payments, deductibles, waiting periods, exclusions, and pre/post-hospitalization windows.
- **Document & OCR Pipeline**: Processes hospital bills, prescriptions, discharge summaries, lab reports, and scanned images using PyMuPDF, `pdfplumber`, OpenCV, local ONNX **RapidOCR**, and Tesseract fallback.
- **Grounded Hybrid RAG Assistant**: Combines 384-d `pgvector` semantic search and PostgreSQL full-text search via Reciprocal Rank Fusion (RRF) with page-level citations and explicit uncertainty handling.
- **Stateful Claim Assessment & Reimbursement Engine**: Orchestrates a 7-node LangGraph workflow alongside a pure-Python `Decimal` reimbursement calculator, claim readiness scoring, rejection risk indicators, and deterministic + `IsolationForest` billing anomaly detection.
- **Role-Based Workflows**: Supports Policyholder, Claim Reviewer, and Administrator views, including appeal letter generation and PDF report export.

---

## Tech Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Hook Form, Zod, Recharts
- **Backend**: Python 3.11, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, `structlog`, Prometheus metrics
- **Database & Vector Search**: PostgreSQL 16 + `pgvector` (`vector(384)`)
- **AI & Document Intelligence**: OpenRouter API, LangGraph, LangChain Core, ONNX Runtime (`all-MiniLM-L6-v2`), RapidOCR, PyMuPDF, `pdfplumber`, scikit-learn
- **Infrastructure & CI/CD**: Docker, Docker Compose, Caddy, Amazon ECR, Amazon EC2, Amazon S3, AWS Systems Manager (SSM), GitHub Actions (OIDC)

---

## Architecture Overview

```text
User Browser
    │
    ▼  HTTP (:80) / HTTPS (:443)
Caddy Reverse Proxy (EC2)
    │
    ▼  127.0.0.1:8001
ClaimAI Container (ECR → EC2)
  ├── FastAPI REST API + Static React SPA
  ├── ONNX Runtime (384-d Embeddings) + RapidOCR
  └── LangGraph Workflow + In-Process Worker
    │
    ├──────────────────────────┐
    ▼                          ▼
PostgreSQL 16 + pgvector    OpenRouter API
(EBS Volume + S3 Backups)   (Free-Tier LLM)
```

---

## Local Setup & Installation

### 1. Environment Variables

Copy `.env.example` to `.env` and configure the required values:

```powershell
copy .env.example .env
```

Key variables in `.env`:
- `OPENROUTER_API_KEY` — OpenRouter API key for LLM inference (or set `ENABLE_MOCK_LLM=true` for offline testing)
- `JWT_SECRET` — Cryptographically random secret for signing JWT tokens
- `DATABASE_URL` — PostgreSQL connection string

### 2. Run with Docker Compose (Recommended)

```powershell
docker compose up -d --build
```

Local URLs:
- **Web App**: http://localhost:5173
- **API Docs**: http://localhost:8001/docs
- **Readiness Probe**: http://localhost:8001/api/v1/health/ready

### 3. Local Development & Tests

```powershell
# Set up Python virtual environment (.venv) and frontend dependencies
.\scripts\setup.ps1 -InstallDev

# Seed demo reviewer/admin accounts
.\.venv\Scripts\python.exe .\scripts\seed_staff_accounts.py

# Run unit, integration, and security tests
.\scripts\run_tests.ps1
```

---

## AWS Deployment Overview

ClaimAI is deployed in **`us-east-1`** using a two-container Docker Compose stack (`claimai-backend` + `claimai-postgres`):
- **CI/CD**: GitHub Actions (`.github/workflows/deploy.yml`) authenticates via AWS IAM OIDC, runs Ruff lint and Pytest checks, builds `backend/Dockerfile`, pushes tagged images to Amazon ECR, and triggers AWS Systems Manager (`ClaimAI-Deploy`) on EC2.
- **Database & Backups**: PostgreSQL 16 with `pgvector` persists on an encrypted EBS `gp3` volume, with automated daily `pg_dump` backups encrypted (`SSE-AES256`) and uploaded to Amazon S3.

---

## Security Note

- `.env` files, API keys, and JWT secrets are excluded from Git and never exposed in logs or client code.
- Pre-LLM PII redaction masks personal identifiers (Aadhaar, PAN, phone, email, DOB) before external LLM calls.
- PostgreSQL (`5432`) and FastAPI (`8001`) are isolated from the public internet; only Caddy (`80`/`443`) is exposed.
