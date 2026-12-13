# ClaimAI — Proposed AWS Serverless Architecture (ap-south-1)

> Design only. Nothing is provisioned. All prices/limits cited are to be re-verified in the AWS Pricing Calculator and service quotas pages before deployment.

## 1. Target topology

```mermaid
flowchart TB
  U[Browser] --> CF["CloudFront (default *.cloudfront.net domain)"]
  CF -->|"OAC, /* static"| S3W[("S3: web assets")]
  U -->|"HTTPS /api/*"| APIGW["API Gateway HTTP API (throttled)"]
  APIGW --> LAPI["Lambda: claimai-api (arm64, FastAPI via Mangum, ~1 GB)"]
  LAPI --> DDB[("DynamoDB: claimai-main (on-demand)")]
  LAPI --> S3D[("S3: documents (private, SSE)")]
  LAPI -->|"presign"| U
  U -->|"presigned POST/GET"| S3D
  S3D -->|"ObjectCreated uploads/"| SQSI["SQS: ingest-queue (+DLQ)"]
  LAPI -->|"assess / reprocess"| SQSJ["SQS: jobs-queue (+DLQ)"]
  SQSI --> LW["Lambda: claimai-worker (arm64, 3 GB, 5-10 min)"]
  SQSJ --> LW
  EBS["EventBridge Scheduler (daily 03:30 UTC = 09:00 IST)"] --> LSCH["Lambda: scheduler task (api image, different handler)"]
  LSCH --> DDB
  LW --> DDB
  LW --> S3D
  LW -.optional.-> S3V[("S3 Vectors index")]
  LAPI -.optional.-> S3V
  LAPI --> OR["OpenRouter (free models)"]
  LW --> OR
  SSM["SSM Parameter Store (SecureString)"] --> LAPI
  SSM --> LW
  LAPI --> CW["CloudWatch Logs + EMF metrics + Alarms"]
  LW --> CW
  ECR[("ECR: api + worker images")] -.image source.-> LAPI
  ECR -.image source.-> LW
```

No VPC, no NAT Gateway, no interface endpoints, no WAF, no KMS customer keys, no provisioned concurrency — each would break the ₹500 ceiling (see cost report).

## 2. Component decisions

| Concern | Decision | Why / trade-off |
|---|---|---|
| API runtime | FastAPI retained, wrapped by **Mangum** (or Lambda Web Adapter) in a container image | Reuses 50 routes; avoids rewriting handlers. Cold-start cost mitigated by a lean API image (§4). |
| API front door | **HTTP API** (not REST API) | ~$1/M vs ~$3.5/M. Limits: 30 s integration timeout, 10 MB payload, **no response streaming, no WAF, no usage plans**. |
| Static site | S3 + CloudFront (OAC) + response-headers policy | Adds the security headers Nginx lacks. SPA fallback via custom error response 403/404 → `/index.html`. |
| Same-origin `/api` | CloudFront second origin → API Gateway, behaviour `/api/*` (caching disabled) | Keeps the frontend's `/api/v1` relative URL and avoids CORS. Adds CloudFront request cost; alternative is direct API Gateway URL + strict CORS (cheaper, needs `VITE_API_BASE`). |
| Persistence | **DynamoDB on-demand**, one main table + GSIs (see `DATABASE_MIGRATION_PLAN.md`) | Serverless, ~₹0 idle. Requires a full data-layer rewrite (95 call sites). |
| Documents | S3 private bucket, **presigned POST** upload, short-lived presigned GET download | Bypasses 6 MB Lambda / 10 MB HTTP API payload limits (current max upload is 25 MB). |
| Background work | **SQS → Lambda** (ingest queue, jobs queue, DLQs) | Replaces Celery worker; at-least-once delivery ⇒ idempotent handlers required. |
| Scheduling | **EventBridge Scheduler** cron → Lambda | Replaces Celery Beat (only one schedule exists). |
| Vector search | Default: **embeddings stored in DynamoDB, in-Lambda brute force** (identical to today's algorithm). Optional: **S3 Vectors** behind a `VectorIndex` interface | See §3 and `LAMBDA_COMPATIBILITY_REPORT.md`. |
| Embeddings | **ONNX Runtime** + `tokenizers` with an exported/quantized MiniLM-L6-v2 (384-d) | Removes PyTorch (≈1.1 GB incl. transformers/sympy). Needs numerical-parity test. |
| OCR | RapidOCR (ONNX) + PyMuPDF in the **worker** image; Tesseract dropped | Smaller image; RapidOCR already primary. |
| Secrets | SSM Parameter Store **SecureString (standard tier)** | Free vs Secrets Manager $0.40/secret/month. No automatic rotation (manual). |
| Observability | CloudWatch Logs (7-day retention) + **EMF** custom metrics + a few alarms | Replaces `/metrics` Prometheus endpoint. |
| LLM | OpenRouter free models, unchanged, via public internet from Lambda | No NAT needed because Lambda is not in a VPC. |

## 3. Request flows

### 3.1 Document / policy upload (replaces synchronous in-request OCR)
```mermaid
sequenceDiagram
  participant FE as Browser
  participant API as Lambda api
  participant S3 as S3 documents
  participant Q as SQS ingest
  participant W as Lambda worker
  participant D as DynamoDB
  FE->>API: POST /documents/uploads {filename,size,type}
  API->>API: authz, size/type precheck, create DOC#id status=pending_upload
  API-->>FE: presigned POST (key uploads/{user}/{docId}, 5 min, 1B-25MB)
  FE->>S3: POST file directly
  S3-->>Q: ObjectCreated event
  Q->>W: batch of 1
  W->>S3: GetObject (stream to /tmp)
  W->>W: magic-byte + bomb checks, hash, dedupe
  W->>W: OCR/parse, extract, chunk, embed (ONNX)
  W->>D: write pages/fields/chunks (idempotent, status=completed)
  W->>S3: copy to documents/{user}/{docId}, delete uploads/ object
  FE->>API: GET /documents/{id} (poll status every 2 s)
```
*Behaviour change:* the UI must poll `processing_status` (`pending_upload → processing → completed | failed`) instead of getting results from the POST.

### 3.2 Claim assessment (replaces sync `/claims/assess`)
`POST /claims/{id}/assess-async` (already exists in the repo as of this analysis) → job item in DynamoDB → SQS `jobs-queue` → worker runs the LangGraph workflow → UI polls `GET /jobs/{id}`. Measured end-to-end ≈ 45 s, far above API Gateway's 30 s cap, so synchronous mode cannot be kept.

### 3.3 Chat
Two options (decision requested):
1. **Async + poll (recommended):** `POST …/ask` returns `202 {message_id}`; client polls `GET …/messages`. Works with HTTP API; matches today's *simulated* streaming (no real token streaming is lost).
2. **Lambda Function URL with response streaming** behind CloudFront (OAC + SigV4). True SSE, up to 15 min; adds a second auth surface and CloudFront-Lambda OAC configuration.

### 3.4 Retrieval (hybrid, per user)
```mermaid
flowchart LR
  Q[query] --> E["embed_query (ONNX, ~30-60 ms warm)"]
  E --> L["DynamoDB Query PK=CHUNKS#user (paginated, cached per warm container)"]
  L --> D["dense cosine over decoded float32 vectors"]
  L --> K["keyword score (same _keyword_score)"]
  D --> F[RRF]
  K --> F
  F --> RR["blend rerank (unchanged)"]
  RR --> C[top-k + citations]
```
Optional scale path: replace "dense" stage with `S3 Vectors QueryVectors(filter={user_id, policy_version_id})` and fetch chunk text with `BatchGetItem`.

## 4. Image / function layout

| Function | Image | Memory / timeout | Contents | Est. size* |
|---|---|---|---|---|
| `claimai-api` (also scheduler & job-submit handlers) | `Dockerfile.lambda-api` | 1024 MB / 29 s | fastapi, mangum, pydantic, pyjwt, bcrypt, boto3, httpx, tokenizers + onnxruntime + MiniLM int8 (query embedding), numpy | 350–500 MB |
| `claimai-worker` | `Dockerfile.lambda-worker` | 3008 MB / 600–900 s | api deps + PyMuPDF, pdfplumber, RapidOCR (+ONNX models), opencv-headless, pillow, langgraph, langchain-core, reportlab | 0.9–1.3 GB |
\*estimates; to be measured in Phase 5.

Existing `backend/Dockerfile` and `docker-compose.yml` stay untouched; new Dockerfiles live beside them.

## 5. Service dependency matrix

| Service | Depends on | Failure impact |
|---|---|---|
| CloudFront | S3 web, API Gateway | Site unreachable |
| API Gateway | `claimai-api` | All API calls 5xx |
| `claimai-api` | DynamoDB, S3, SSM, OpenRouter (chat/appeal text only) | LLM down ⇒ deterministic fallback text (existing behaviour) |
| `claimai-worker` | SQS, S3, DynamoDB, SSM, OpenRouter | Jobs retry ×3 then DLQ; UI shows `failed` |
| Scheduler | EventBridge Scheduler, DynamoDB | Deadline reminders delayed |

## 6. Mumbai (ap-south-1) availability

| Service | Status | Note |
|---|---|---|
| Lambda (arm64, container images), API Gateway HTTP API, DynamoDB, S3, SQS, ECR, SSM, CloudWatch, EventBridge Scheduler, IAM | Available | Standard regional services |
| CloudFront | Global | Certificate for a *custom* domain must be in `us-east-1` (default domain needs none) |
| **S3 Vectors** | Reported as available in ap-south-1 by AWS documentation summaries consulted | New service; **re-confirm in the console / `aws s3vectors` before use**; design keeps it optional |

## 7. Acceptance criteria for the architecture

1. `terraform/SAM validate` + `cfn-lint` clean; zero resources outside ap-south-1 except CloudFront edge.
2. All 50 routes reachable through CloudFront `/api/*` with identical status codes in the contract test-suite.
3. No public S3 access (Block Public Access on; bucket policy denies non-TLS).
4. Idle monthly bill forecast ≤ ₹60; moderate scenario ≤ ₹350 (budget alarm at ₹400).
5. No resource that bills hourly (NAT, interface endpoint, ALB, provisioned concurrency, KMS CMK, WAF) exists.
