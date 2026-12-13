# ClaimAI — Implementation Roadmap (phased, with dual-mode strategy)

> Nothing below starts until you approve. Phases 0–6 are **local-only** (no AWS account needed); AWS resources appear first in Phase 7, again behind an explicit go-ahead.

## 1. Dual-mode strategy (Docker Compose ⇄ AWS)

Principle: **ports & adapters**. The business logic (rules engine, readiness, risks, anomalies, extraction, workflow) stays untouched; infrastructure sits behind interfaces selected by `DEPLOY_MODE=local|aws`.

```mermaid
flowchart LR
  subgraph Core["Core (unchanged logic)"]
    R[rules_engine] --- X[extraction] --- G[workflows / LangGraph] --- RAG[rag scoring]
  end
  Core --> P1["Repository ports (users, docs, claims, chat…)"]
  Core --> P2["ObjectStore port (StorageBackend, exists)"]
  Core --> P3["JobQueue port"]
  Core --> P4["VectorIndex port"]
  Core --> P5["Embedder port"]
  Core --> P6["Secrets/Config port"]
  P1 --> L1["local: SQLAlchemy + PostgreSQL"]
  P1 --> A1["aws: DynamoDB"]
  P2 --> L2["local: filesystem"]
  P2 --> A2["aws: S3 + presigned"]
  P3 --> L3["local: Celery + Redis"]
  P3 --> A3["aws: SQS + Lambda"]
  P4 --> L4["local: in-DB brute force / pgvector"]
  P4 --> A4["aws: DynamoDB brute force | S3 Vectors"]
  P5 --> L5["local: sentence-transformers or ONNX"]
  P5 --> A5["aws: ONNX Runtime"]
```

Rules for keeping both modes healthy:
1. **Do not edit** `docker-compose.yml`, `backend/Dockerfile`, or existing requirements for AWS needs; add `backend/Dockerfile.lambda-api`, `backend/Dockerfile.lambda-worker`, `requirements-api.txt`, `requirements-worker.txt`, and an `infra/aws/` IaC folder (AWS SAM recommended: native ECR-image Lambda support, small footprint).
2. One test-suite, **contract tests parametrised over adapters** (`pytest -m "local or aws_local"`). AWS adapters tested locally with moto / LocalStack community (S3, SQS, DynamoDB, SSM) or DynamoDB Local; no AWS account required until Phase 7.
3. Compose gets an *optional* profile (`--profile aws-local`) that adds DynamoDB Local + LocalStack for developers; default `docker compose up` remains exactly what works today.
4. CI matrix: `local` (Postgres service) and `aws-local` (moto) must both pass the same regression gates.
5. Config precedence: environment > SSM (AWS mode) > defaults; `DEPLOY_MODE` is the only switch; no `if aws:` scattered in handlers (factory in a single `app/core/container.py`).
6. Frontend unchanged between modes except for the upload/poll flows, which are **implemented in both modes** (in local mode the "presigned" URL points to a local upload endpoint) so one UI serves both.

## 2. Phases

| # | Phase | Key deliverables | Est. effort | Exit / acceptance criteria |
|---|---|---|---|---|
| 0 | **Decisions & baselines** | Approve this plan; choose chat mode (poll vs Function-URL streaming); freeze regression baselines (32-case RAG, 14 claim scenarios, 14 fixtures, Playwright journey, security suite); fill the 8 testing reports from the pending Docker test task | 0.5 d | Baseline JSONs committed; ₹/USD & GST parameters agreed |
| 1 | **Ports & adapters refactor (local mode only)** | Repository interfaces + SQLAlchemy implementation of the 95 call sites; `JobQueue`, `VectorIndex`, `Embedder`, `Secrets` ports; container/factory; no behaviour change | 4–6 d | 100 % of existing tests pass unchanged; Playwright journey green on Compose; diff shows no logic change |
| 2 | **Embedding/ONNX parity** | Export + int8 quantise MiniLM-L6-v2; `Embedder` ONNX adapter; parity script | 1–2 d | cosine ≥ 0.99 on 500 chunks; 26-query Recall@3 ≥ 1.00 & MRR ≥ 0.97 |
| 3 | **DynamoDB repositories (tested locally)** | Key design implemented; repos for all entities; cursor pagination; counters; TTL items; idempotent ingest/assessment writes | 6–9 d | Repository contract tests green for both backends; 11 IDOR probes pass; retrieval parity (top-3 IDs identical) |
| 4 | **Object storage & async ingest** | `S3ObjectStore`; presigned POST/GET endpoints (both modes); async ingest handler; frontend upload→poll; document delete workflow | 4–5 d | Upload abuse suite 100 % rejected; 14 fixtures reach the baseline accuracy (12/12 cls, ≥ 73/74 fields); delete leaves no residue |
| 5 | **Async jobs, scheduling, Lambda images** | SQS job adapter; assessment/chat/appeal async + polling UI; scheduler handler; two Lambda Dockerfiles; run via Lambda RIE locally; DynamoDB counters for rate-limit/budget | 4–6 d | Images ≤ 600 MB / ≤ 1.5 GB; local RIE invocations pass; 14 claim scenarios unchanged; cold/warm timings recorded |
| 6 | **IaC + pre-deploy review** | SAM template (Lambda, HTTP API, DynamoDB, S3, SQS+DLQ, Scheduler, SSM params, CloudFront, alarms, budgets, lifecycle rules); `cfn-lint`; IAM simulation; final cost model re-run with measured GB-s | 3–4 d | Lint clean; policy review signed off; projected moderate bill ≤ ₹350 |
| 7 | **First AWS deployment** (needs your explicit approval + AWS account/credentials via SSO) | Deploy to ap-south-1 **dev** stack; seed synthetic data; smoke tests via CloudFront | 2 d | Health OK; all 50 routes pass contract tests; budgets/alarms fire on test; no resource outside inventory |
| 8 | **Validation on AWS** | Playwright journey on CloudFront URL; security suite; controlled load (≤ 5k requests, mocked LLM header) + a few live OpenRouter calls; cost check after 7 days | 2–3 d | Playwright 18/18; IDOR 11/11; p95 non-LLM API ≤ 500 ms warm; cold-start targets met; 7-day cost extrapolation ≤ ₹350 |
| 9 | **Hardening & handover** | Runbooks (rotate secrets, teardown, DLQ replay), README for both modes, final reports | 1–2 d | Teardown script removes all `app=claimai` resources; docs reviewed |

Total ≈ **28–40 working days** of engineering if executed serially; Phase 3 (data layer) is ~50 % of the risk and effort.

## 3. Testing strategy per layer

| Layer | Tests |
|---|---|
| Unit | Existing 20 backend tests + adapter unit tests |
| Contract | Same suite against each adapter (Repository, ObjectStore, JobQueue, VectorIndex, Embedder) |
| Integration (local) | Compose (local) and moto/LocalStack (aws-local) |
| Lambda | RIE invocations with recorded API Gateway v2 events; SQS batch events incl. duplicates and poison messages |
| E2E | Playwright (18 sections today) against both stacks |
| Quality | RAG 32 cases, extraction 14 fixtures, claim scenarios 14, anomaly P/R/F1 — thresholds = current measured values |
| Security | Existing probes + presigned-URL and IAM tests |
| Performance | Warm/cold latency histograms, GB-s per operation → feed cost model |
| Chaos | Kill worker mid-ingest; duplicate SQS delivery; OpenRouter 404/429/timeouts (already mocked) |

## 4. Feature-impact register (what changes for users)

| Feature | Impact | Mitigation |
|---|---|---|
| Document/policy upload | Direct-to-S3, **async processing**, UI polls status (2–10 s extra) | Progress indicator; same final data |
| Claim assessment | Sync → async + polling (already needed: ≈45 s) | Existing "Processing" lifecycle view |
| Chat | Poll-based answer (no real streaming lost); or Function URL SSE | Decision in Phase 0 |
| Appeal generation | LLM call async or ≤ 29 s sync with fallback letter | Poll if > 20 s |
| PDF report/appeal export | Generated in Lambda (reportlab) and returned/presigned | None |
| Pagination | Cursor-based instead of `skip/limit` | Frontend adapt |
| Admin dashboard counts | From counters; eventually consistent | Rebuild-counters admin job |
| Rate limiting | Throttle + DynamoDB counters | Stricter, documented limits |
| Cold starts | First request after idle slower (≈ 2–8 s target) | Loading states; optional 5-min warmer |
| `/metrics`, Prometheus | Removed in AWS mode (CloudWatch EMF instead) | Local mode keeps it |
| Tesseract fallback | Not in AWS image | RapidOCR only |
| ML anomaly (IsolationForest) | Possibly replaced by MAD/z-score or kept in worker only | Re-measure P/R/F1 (baseline 1.000/1.000/1.000 on synthetic) |
| Evaluation / benchmark tables | Dropped | Already hidden from UI |
| Alembic migrations | Local mode only; AWS uses IaC table definitions | Document |
| Celery Beat | EventBridge Scheduler | Same 09:00 IST schedule |

## 5. Go / No-go checkpoints

- After Phase 1: refactor shows no regressions → continue.
- After Phase 3: if DynamoDB effort > 1.5× estimate → switch to a §8 fallback in the DB plan.
- After Phase 5: if worker image > 1.5 GB or cold start > 10 s → revisit ONNX/OCR choices.
- After Phase 6: if cost model > ₹400 at moderate load → apply the alternatives list before deploying.
