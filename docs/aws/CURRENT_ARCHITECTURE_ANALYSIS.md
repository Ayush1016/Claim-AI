# ClaimAI — Current Architecture Analysis (as-is, Docker Compose)

> **Scope:** analysis only. No AWS resources were created and no application code was modified.
> **Method:** every figure below was measured from the repository or the running Docker stack on 2026-12-12 unless marked *(estimate)*.

## 1. Runtime topology (Docker Compose, `docker-compose.yml`)

```mermaid
flowchart LR
  B[Browser] -->|":5173"| N["frontend: Nginx + React build (102 MB image)"]
  N -->|"/api/ proxy"| A["backend: FastAPI/Uvicorn (3.52 GB image)"]
  A --> P[("PostgreSQL 16 + pgvector")]
  A --> R[("Redis 7")]
  A --> FS[/"volume: document_storage"/]
  A -->|HTTPS| OR["OpenRouter (free models)"]
  W["celery_worker (same image, concurrency=1)"] --> P
  W --> R
  W --> OR
  BT["celery_beat (same image)"] --> R
  M["migrate (alembic upgrade head, exits 0)"] --> P
  A --- MC[/"volume: model_cache (HF, 88 MB)"/]
```

All four Python services run the **same 3.52 GB image** (`claimai-backend:local`).

## 2. Code base facts

| Item | Measured value |
|---|---|
| Backend Python LOC (`backend/app`) | ≈ 6,285 |
| REST route handlers (`app/api/v1/*.py`) | 50 across 10 routers: auth, users, documents, policies, claims, appeals, chat, notifications, ops (dashboard/admin/jobs), health |
| PostgreSQL tables | 35 application tables (+ `alembic_version`) |
| Direct ORM call sites (`db.query(`) in api/workflows/services/rag | **95** — handlers query SQLAlchemy models directly; there is **no repository layer** |
| Aggregate / join usage in API handlers | 9 (`func.count/sum`, `outerjoin`) — dashboard summary, admin overview, retrieval join |
| Celery tasks | **2**: `run_claim_assessment_task`, `check_deadlines_and_notify` |
| Celery Beat schedule | **1** entry: daily 09:00 (Asia/Kolkata) deadline notifier |
| Storage abstraction | `StorageBackend` exists (`app/storage/base.py`); `get_storage()` raises `NotImplementedError` for `s3` — **an S3 slot is already reserved** |

## 3. Dependency weight inside the image (`du` of site-packages)

| Package | Size (MB) | Needed on AWS? |
|---|---:|---|
| torch (CPU) | 814 | Avoidable (replace with ONNX Runtime) |
| opencv_python.libs + opencv_python_headless.libs + cv2 | 203 + 84 + 95 | Duplicate OpenCV builds (non-headless pulled by `rapidocr`); keep one headless |
| transformers | 119 | Avoidable with ONNX + `tokenizers` |
| scipy (+libs) | 113 + 30 | Only via scikit-learn |
| sympy | 80 | Torch transitive; avoidable |
| onnxruntime | 78 | Needed (already used by RapidOCR) |
| pymupdf | 65 | Needed (worker only) |
| scikit-learn | 51 | Used by 1 feature (IsolationForest); replaceable |
| numpy | 45 + 28 | Needed |
| Tesseract binaries | ≈ 15 + apt libs | Optional fallback; RapidOCR is primary |
| HF model cache `/models` | 88 | all-MiniLM-L6-v2 weights |

## 4. Key behaviours that drive the migration design

1. **Document ingestion is synchronous inside the HTTP request** (`ingest_and_process_document` → OCR → fields → chunk → embed → insert). The `documents` Celery queue is declared but unused. Measured upload latency: native PDF 0.24–0.62 s, scanned image/PDF 4.7–5.2 s (12-core host).
2. **Retrieval is brute force in Python** (`app/rag/retriever.py`): it loads *all* of the user's chunks and embeddings, then computes cosine similarity and a Python keyword score. pgvector `<=>` operators and PostgreSQL full-text search are **not used at query time** despite being installed. Corpora are per-user and small, so this is cheap — and it means vector DB features are *not* a hard dependency.
3. **"hybrid_rerank" is not a cross-encoder.** It is RRF + a weighted blend of lexical and dense scores. `reranker_model` exists in `config.py` but is never loaded. (Measured 32-case evaluation: dense, hybrid and hybrid_rerank all gave Recall@3 = 1.00, MRR 0.9808.)
4. **Embeddings:** `sentence-transformers/all-MiniLM-L6-v2` (384-d, normalized) with a deterministic hash fallback when weights are unavailable. Query-time embedding is on the request path of chat, appeals, and claim assessment. Measured: 26.6 ms mean (warm).
5. **Process-local state** that will not survive Lambda: in-memory rate limiter (`InMemoryRateLimiter`), in-memory retrieval cache, in-memory LLM daily budget tracker, in-memory circuit breaker / model cool-down (now a process singleton).
6. **Chat "streaming" is simulated:** the full LLM answer is generated first, then split into SSE tokens. Real latency to first token = full generation time.
7. **LLM latency is dominated by free OpenRouter models:** mean 8.5 s per grounded answer after fixes (earlier up to 58 s when primary model 404'd), assessment job ≈ 45 s end-to-end.
8. **Auth:** custom HS256 JWT (access 30 min / refresh 7 d), refresh tokens hashed in DB with rotation + revocation, bcrypt passwords.
9. **Secrets/config:** `.env` + `pydantic-settings`; OpenRouter key never logged (verified: not present in container logs).
10. **Observability:** structlog JSON logs, Prometheus client metrics (`/metrics` via `prometheus-client`), optional OTel.

## 5. Data model overview (35 tables)

```mermaid
erDiagram
  users ||--o| user_profiles : has
  users ||--o{ refresh_tokens : issues
  users ||--o{ insurance_policies : owns
  insurance_policies ||--o{ policy_versions : versions
  policy_versions ||--o{ policy_clauses : contains
  policy_versions ||--o{ policy_rules : contains
  insurance_policies ||--o{ policy_members : covers
  users ||--o{ documents : uploads
  documents ||--o{ document_pages : has
  documents ||--o{ extracted_fields : has
  documents ||--o{ document_chunks : chunked_into
  document_chunks ||--o| document_embeddings : embedded_as
  users ||--o{ claims : files
  claims ||--o{ claim_documents : attaches
  claims ||--o{ claim_assessments : assessed_by
  claim_assessments ||--o{ claim_assessment_versions : snapshots
  claims ||--o{ reimbursement_calculations : computes
  reimbursement_calculations ||--o{ reimbursement_line_items : itemizes
  claims ||--o{ risk_indicators : flags
  claims ||--o{ anomaly_findings : flags
  claims ||--o{ validation_results : checks
  claims ||--o{ review_tasks : queues
  review_tasks ||--o{ review_decisions : decided_by
  claims ||--o{ appeals : disputes
  users ||--o{ conversations : chats
  conversations ||--o{ messages : holds
  messages ||--o{ citations : cites
  users ||--o{ notifications : receives
  users ||--o{ audit_logs : generates
  users ||--o{ background_jobs : runs
```

Tables with no user-facing feature after the earlier cleanup (candidates to **drop, not migrate**): `evaluation_runs`, `benchmark_runs`; `agent_executions` and `llm_usage` are operational telemetry (see Database plan).

## 6. Frontend

React 18 + TypeScript + Vite, built into a static bundle (673 KB JS / 190 KB gzip). Calls same-origin `/api/v1`. Behaviours relevant to AWS:

- Uploads use `multipart/form-data` through the API (`/documents/upload`, `/policies/upload`).
- Claim wizard calls **synchronous** `POST /claims/assess` and waits.
- Chat uses a plain JSON `POST …/ask` (SSE mode exists in the API but the UI does not require it).
- PDF preview/download fetch binary via `fetchAuthenticatedBlobUrl` with a `Bearer` header.

## 7. Existing quality baseline (to be preserved by migration)

| Area | Result measured against Docker stack |
|---|---|
| Document type classification | 12/12 = 100 % |
| Field extraction (74 ground-truth fields) | 73/74 = 98.65 % |
| Policy term extraction | 39/39 = 100 % |
| Retrieval (26 evidence queries) | Recall@3 = 1.00, MRR = 0.9808 (all three modes) |
| Claim scenarios | 14/14 |
| Security probes (IDOR ×11, JWT forgery, CORS, SQLi, path traversal) | pass; prompt-injection 4/4 blocked after fix |
| Playwright full-site journey | 18 sections, 0 console / page / API errors |

These are the **regression gates** for every migration phase (see `IMPLEMENTATION_ROADMAP.md`).

## 8. Known gaps found during testing that are *independent* of AWS

- Nginx serves **no security headers** (`X-Content-Type-Options`, `X-Frame-Options`, CSP) — CloudFront response-headers policy will fix this on AWS; Nginx config should be fixed for local mode.
- Per-IP limiter of 120 req/min caused HTTP 429s in the load probe (22–64 % "errors" were rate-limit responses, not server faults).
- Local `frontend` Vite dev server on host `[::1]:5173` can shadow the Docker frontend (operational, not architectural).
