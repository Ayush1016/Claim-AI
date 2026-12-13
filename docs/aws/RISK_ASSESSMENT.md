# ClaimAI — Risk Assessment (AWS serverless migration)

Scale — Likelihood (L): 1 low … 5 high; Impact (I): 1 minor … 5 severe; Score = L×I.

| ID | Risk | L | I | Score | Mitigation | Owner/Phase |
|---|---|---:|---:|---:|---|---|
| R1 | **DynamoDB rewrite larger than estimated** (95 ORM call sites, no repository layer) | 4 | 4 | 16 | Ports/adapters first (Phase 1), contract tests, go/no-go gate, fallback options in DB plan | P1–P3 |
| R2 | ONNX embeddings diverge from PyTorch ⇒ retrieval regression | 2 | 4 | 8 | Parity gate (cos ≥ 0.99, Recall@3 ≥ 1.00, MRR ≥ 0.97); re-embed corpus; fallback = hosted embeddings | P2 |
| R3 | **Cross-tenant data leak** through a missing `user_id` filter (DynamoDB keys or S3 Vectors metadata) | 2 | 5 | 10 | Key builders derive partition from authenticated `sub`; single vector-query wrapper that always injects filters; negative tests; 11-case IDOR matrix in CI | P3–P8 |
| R4 | Cold starts hurt UX (API/worker) | 3 | 3 | 9 | Lean images, ONNX, lazy imports, optional 5-min warmer, loading states; measure p95 | P5/P8 |
| R5 | Synchronous 30 s API Gateway cap breaks flows (assessment ≈ 45 s, LLM up to ~58 s) | 5 | 3 | 15 | Convert to async + polling (already required); fallbacks for LLM failures | P5 |
| R6 | **Budget overrun** (log volume, slow free LLM billed as Lambda wait, egress) | 3 | 4 | 12 | Reserved concurrency, retention 7 d, quotas, Budgets ₹300/400/500, anomaly detection, teardown script, 7-day cost check | P6–P8 |
| R7 | Pricing assumptions wrong (₹/USD, GST, CloudFront/S3-egress ⚠ items, summary-sourced prices) | 3 | 3 | 9 | Re-price in AWS Pricing Calculator before Phase 6 exit; keep 37 % headroom at moderate load | P6 |
| R8 | OpenRouter free models: 404/429/timeouts, model removals, rate limits | 5 | 3 | 15 | Already mitigated locally (404 cooldown, fallback list, `openrouter/free`, deterministic fallback text); store model list in SSM; alert on error ratio | ongoing |
| R9 | S3 Vectors new-service limits/availability in Mumbai differ from docs | 2 | 2 | 4 | Optional adapter only; default DynamoDB brute force | P3 |
| R10 | At-least-once SQS delivery ⇒ duplicate ingest/assessment | 4 | 3 | 12 | Idempotent keys, document-level status commit marker, conditional writes, DLQ + replay runbook | P4–P5 |
| R11 | Lambda image build issues on arm64 (onnxruntime/opencv/pymupdf wheels) | 2 | 3 | 6 | Verify wheels early (Phase 2 spike); fall back to x86_64 (+25 % GB-s) | P2/P5 |
| R12 | Presigned URL misuse (leaked URL, oversize, wrong type) | 3 | 3 | 9 | 5-min POST policy with length/type/key conditions, worker re-validation, 60-s GET, `no-store`, abuse test-suite | P4 |
| R13 | Secrets leak (JWT secret/OpenRouter key) | 2 | 5 | 10 | SSM SecureString, redacted logs, log-grep test, no env secrets, OIDC deploy | P6–P8 |
| R14 | Dual-mode drift (local and AWS diverge) | 3 | 3 | 9 | Contract tests on both adapters, CI matrix, single factory, no mode checks in handlers | all |
| R15 | Loss of SQL-only capabilities (ad-hoc reporting, FK integrity, transactions) | 3 | 2 | 6 | Documented; S3 export + Athena later if needed; invariants enforced in repos | P3 |
| R16 | Counters/aggregates drift (admin overview) | 3 | 2 | 6 | Atomic updates, rebuild job, tolerance documented | P3 |
| R17 | Large scanned PDFs exceed 15-min Lambda | 2 | 3 | 6 | Page cap 60, split into page-range messages | P5 |
| R18 | Data durability (no PITR/backups by default) | 2 | 3 | 6 | Synthetic data only now; enable PITR/S3 versioning after cost review before real data | P9 |
| R19 | Regulatory expectations for health data (DPDP etc.) | 2 | 4 | 8 | No compliance claim; synthetic data only; document limits; formal review before real users | before prod |
| R20 | Unfinished prior work: Docker test reports (`reports/testing/*`), nginx security headers, rate-limit load profile | 3 | 2 | 6 | Complete in Phase 0 so baselines are trustworthy | P0 |

## Top risks (score ≥ 12)

1. **R1** DynamoDB rewrite scope · 2. **R5** 30 s API cap · 3. **R8** free-LLM instability · 4. **R6** budget overrun · 5. **R10** duplicate delivery.

## Risk acceptance criteria for go-live

- No open risk with score ≥ 12 without a tested mitigation.
- R3 and R13 have passing automated tests in CI.
- Cost dry-run within ±30 % of the model and under ₹350 at moderate load.
- Teardown/kill-switch executed once successfully in a dev stack.

## Assumptions still requiring your confirmation

1. Chat: poll-based (recommended) vs Lambda Function-URL streaming.
2. Accept DynamoDB data-layer rewrite (≈ 6–9 days) vs fallback database options.
3. Accept dropping Tesseract and (possibly) scikit-learn IsolationForest in the AWS image.
4. Use CloudFront default domain (no Route 53 / custom domain cost).
5. IaC tool: AWS SAM (recommended) vs Terraform/CDK.
6. Exchange rate (₹90/USD) and the traffic assumptions in the cost report.
