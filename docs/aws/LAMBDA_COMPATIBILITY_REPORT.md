# ClaimAI — AWS Lambda Compatibility Report

> Limits quoted are AWS-documented values as I recall them (Lambda: 15 min max timeout, 10,240 MB memory, 10 GB ephemeral `/tmp`, 10 GB uncompressed container image, 6 MB sync payload; API Gateway HTTP API: 30 s integration timeout, 10 MB payload). **Re-verify against the current Quotas pages** before building.

## 1. Verdict summary

| Component | Fits Lambda? | Condition |
|---|---|---|
| FastAPI routes (CRUD, auth, claims read, notifications) | ✅ | Lean image; remove SQLAlchemy/Celery/Redis/Prometheus |
| Document OCR + extraction + embedding | ✅ in **worker** Lambda | 3 GB, ≥ 5 min timeout, ONNX instead of PyTorch |
| LangGraph claim assessment | ✅ in worker | Async only (≈45 s end-to-end > 30 s API limit) |
| Chat / appeal generation (LLM wait 8–58 s) | ⚠️ | Must be async (poll) or Function-URL streaming |
| PyTorch + sentence-transformers in Lambda | ❌ not recommended | 814 MB torch + 119 MB transformers; multi-second cold start; use ONNX |
| Cross-encoder reranker | ✅ (if added) | Not loaded today; ONNX int8 ≈ 25–90 MB |
| Tesseract | ⚠️ | Drop; RapidOCR covers all measured cases |
| Celery worker/beat | ❌ | Replaced by SQS + EventBridge Scheduler |
| In-memory rate-limit / cache / budget / circuit breaker | ❌ semantically broken | Re-implement with API GW throttling + DynamoDB counters |
| `/metrics` Prometheus endpoint | ❌ | Replace with CloudWatch EMF |
| Alembic migrations | n/a | Not used with DynamoDB; table creation in IaC |

## 2. Execution time

| Operation (measured locally) | Duration | Lambda placement |
|---|---|---|
| Typical CRUD / list | 3–60 ms backend | API Lambda |
| Native-PDF ingest | 0.24–0.62 s | Worker (async) |
| Scanned JPEG/PDF ingest (RapidOCR) | 4.7–5.2 s on a 12-core host | Worker; expect **1.5–2.5× slower** at ~1.7 vCPU (3 GB) *(estimate)* |
| Large scanned PDF (e.g. 20 pages @200 dpi) | ≈ 1–2 min *(estimate)* | Worker, within 15 min cap; add page-chunked fan-out if > 40 pages |
| Grounded chat answer (free LLM) | 8.5 s mean, up to ~58 s | Async |
| Claim assessment job | ≈ 45 s | Worker |

API Gateway's hard 30 s cap means **only operations reliably < 25 s may stay synchronous**. Set API Lambda timeout to 29 s.

## 3. Memory & CPU

Lambda CPU scales with memory (~1 vCPU at 1,769 MB). Sizing proposal:

| Function | Memory | Rationale |
|---|---|---|
| api | 1024 MB | bcrypt (cost 12) hashing is CPU-bound; ONNX query-embed needs ~200 MB. Benchmark 768/1024/1536 MB — billing is GB-seconds so faster CPU can be cheaper. |
| worker | 3008 MB | RapidOCR + OpenCV + PyMuPDF page rasters at 200 dpi (~15 MB/page) + ONNX model |

Measured container RSS today: backend 1.02 GB (includes PyTorch + loaded model), worker 538 MB. After removing PyTorch the API process should be well below 512 MB *(estimate; to be measured)*.

## 4. Cold starts

| Factor | Current image | Mitigation |
|---|---|---|
| Image size 3.52 GB (uncompressed) | Lambda supports it (<10 GB) but init includes importing torch/transformers/langgraph (multi-second) | Split images; drop torch (§6) |
| Module import of LangGraph / langchain-core inside `claims.py` | Pulled in by every API cold start | Lazy-import workflow in worker only |
| Model load (SentenceTransformer ~88 MB) | 3–8 s *(estimate)* | ONNX int8 MiniLM (~23 MB) loads in < 0.5 s |
| bcrypt/passlib import | small | none |

Targets (to be validated in Phase 5): API cold start ≤ 3 s p95, worker cold start ≤ 8 s p95, warm API p95 ≤ 500 ms (non-LLM). Provisioned concurrency is **rejected** (hourly cost). Optional cheap warm-pinger: EventBridge Scheduler every 5 min ≈ 8,640 invocations/month (< ₹5).

## 5. Ephemeral storage (`/tmp`)

- Default 512 MB; configure worker to 2 GB if needed (billed per GB-s above 512 MB, small).
- Stream the S3 object to `/tmp` (not memory) for ≤ 25 MB files; delete after processing.
- Do **not** write `HF_HOME`/model caches at runtime — bake models into the image (read-only filesystem except `/tmp`).
- Tesseract/RapidOCR temp files must target `/tmp` (verify `TMPDIR`).

## 6. Image-size reduction plan

| Action | Saves | Risk |
|---|---:|---|
| Remove `torch`, `transformers`, `sympy`, `sentence-transformers` → `onnxruntime` + `tokenizers` | ≈ 1.0–1.1 GB | Embedding parity (see §7) |
| Single OpenCV build (`opencv-python-headless` only; pin `rapidocr` extras so non-headless isn't pulled) | ≈ 200–300 MB | None |
| Remove scikit-learn/scipy (replace IsolationForest with robust z-score/MAD, or keep in worker only) | ≈ 190 MB | Anomaly "ML" behaviour change; must re-run anomaly P/R/F1 |
| Remove Tesseract + apt libs | ≈ 60–100 MB | Loses fallback OCR |
| API image excludes PyMuPDF, pdfplumber, OpenCV, RapidOCR, reportlab*, langgraph | ≈ 400 MB | *PDF report endpoints (`/report/pdf`) need reportlab (~10 MB) — keep it in API or move to worker |
| Multi-stage build, `--no-cache-dir`, strip `__pycache__`/tests | 5–10 % | None |
| `arm64` build (Graviton) — 20 % cheaper GB-s | cost | Verify arm64 wheels for onnxruntime, opencv-headless, pymupdf, rapidocr models (all publish aarch64 wheels at time of writing — verify) |

Estimated result: API 350–500 MB, worker 0.9–1.3 GB (vs 3.52 GB today). **Dependency split:** `requirements-api.txt`, `requirements-worker.txt`, `requirements-local.txt` (current full set, untouched for Compose).

## 7. PyTorch / sentence-transformers / reranker analysis

| Option | Image | Cold start | Quality | Verdict |
|---|---|---|---|---|
| A. Keep PyTorch CPU in a Lambda image | +1 GB | slow, memory ≥ 2 GB | exact | Works, but costly and slow; fallback only |
| **B. ONNX Runtime MiniLM-L6-v2 (fp32 or int8)** | +25–90 MB | fast | cosine vs torch ≥ 0.99 expected *(verify)* | **Recommended** |
| C. Hosted embeddings (Bedrock Titan, OpenRouter embedding models) | none | network RTT | different vectors ⇒ re-embed corpus; Bedrock regional availability/cost unverified; sends text to a third party | Alternative if B parity fails |
| D. Drop dense retrieval, keyword-only | none | none | measured dense/hybrid recall equal on small corpora, but multi-doc semantic queries would regress | Not recommended |

Acceptance gate for B: for the 26-query evaluation set, Recall@3 ≥ 1.00 and MRR ≥ 0.97 (current 1.00 / 0.9808); mean cosine similarity between torch and ONNX vectors on 500 sample chunks ≥ 0.99. Existing stored vectors are NOT reused unless parity is proven; otherwise re-embed (cheap).

Reranker: nothing to migrate today (blend heuristic is pure Python). If a real cross-encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) is later enabled, run it in the worker/API via ONNX on ≤ 15 candidates (≈ 100–300 ms *(estimate)*).

## 8. OCR compatibility

- RapidOCR: `onnxruntime` CPU, models bundled in the wheel — Lambda-compatible, needs write access only to `/tmp`.
- PyMuPDF/pdfplumber: pure wheels, manylinux/aarch64 available — compatible.
- OpenCV headless: compatible; avoid GUI libs (`libGL` not needed with headless).
- Tesseract: needs OS package; skip on Lambda.
- Page-count guard already exists (`max_pdf_pages=150`); on Lambda lower to **60** and split larger PDFs across multiple SQS messages (page ranges) to stay within 15 min.

## 9. Other Python-runtime incompatibilities to resolve (code changes later)

1. `InMemoryRateLimiter`, `RetrievalCache`, `DailyBudgetTracker`, `CircuitBreaker`, model cooldown map → per-container only. Replace with API Gateway route throttling + DynamoDB atomic counters (with TTL).
2. `threading` background model warm-up in `lifespan` — not applicable; use lazy init with module-level singleton (Lambda reuses the environment).
3. `asyncio.run()` inside synchronous workflow nodes is OK in the worker, but blocking sync code inside async FastAPI endpoints under Mangum should be audited.
4. SSE endpoint cannot stream via HTTP API (buffered).
5. `.env`-file loading (`pydantic-settings`) → read from environment + SSM at cold start.
6. Local-path storage (`StorageBackend.local_path`) must not be assumed; S3 adapter must stream to `/tmp` where libraries require files.
7. `Content-Disposition` PDF downloads of generated reports: generate in-memory (< 6 MB) or store to S3 and return a presigned GET.

## 10. Acceptance criteria

- API image ≤ 600 MB, worker image ≤ 1.5 GB (uncompressed, measured).
- Cold start p95 and warm p95 meet §4 targets in a 100-invocation test.
- ONNX parity gates (§7) pass on the held-out evaluation data.
- Worker processes all 14 synthetic fixtures with extraction accuracy ≥ the current baseline (classification 12/12, fields ≥ 73/74).
- No import of `torch`, `sqlalchemy`, `celery`, `redis` in the API/worker AWS images (`pip list` assertion).
