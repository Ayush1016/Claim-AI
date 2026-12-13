# ClaimAI — Database Migration Plan (PostgreSQL → DynamoDB, with S3 / S3 Vectors)

## 1. Bottom line

DynamoDB is **practical but not a lift-and-shift**. All 35 tables can be represented, and no *user-visible* feature fundamentally depends on SQL joins, but:

- The code has **no repository layer** — 95 `db.query(...)` call sites in handlers/workflows/services talk to SQLAlchemy models. The migration is a **data-access rewrite**, not a config change.
- Lost for free: foreign keys, `ON DELETE CASCADE`, multi-row ACID transactions (DynamoDB transactions cap at 100 items), ad-hoc filters/sorting, `COUNT(*)`, offset pagination.
- Gained: ~₹0 idle cost, no connection pooling, no DB patching, no VPC.

**Recommendation:** proceed with DynamoDB *only if* a ~2–3 week data-layer rewrite behind interfaces is acceptable (see roadmap). If not, see §8 fallback options (they sit outside the originally proposed service list).

## 2. Table-by-table disposition

| Postgres table(s) | AWS target | Notes |
|---|---|---|
| users, user_profiles | DynamoDB `USER#id` / `PROFILE`; email uniqueness item `EMAIL#email` | Unique email via `TransactWriteItems` with `attribute_not_exists` |
| refresh_tokens | DynamoDB `RT#sha256` item + **TTL** | O(1) lookup by hash; TTL replaces cleanup; revoke = set `revoked_at` |
| insurance_policies, policy_versions, policy_members, policy_clauses, policy_rules | DynamoDB under `USER#id` (policy header) and `POLICY#id` partition (versions, clauses, rules, members) | Parent/child reads by partition Query |
| documents | DynamoDB `USER#id` / `DOC#id` + S3 object | Binary in S3 (`storage_key` becomes S3 key) |
| document_pages | DynamoDB `DOC#id` / `PAGE#0001`; if > ~300 KB total, S3 JSON `pages/{docId}.json` | Item limit 400 KB; page text ≈ 1–8 KB |
| extracted_fields | DynamoDB `DOC#id` / `FIELD#name` | Edit + audit preserved |
| document_chunks + document_embeddings | DynamoDB `CHUNKS#user` / `DOC#docId#idx` incl. `embedding` as **Binary float32 (1,536 B)** | Default retrieval store (see §5). Optional mirror to S3 Vectors |
| claims, claim_documents | `USER#id` / `CLAIM#id`; GSI for reviewer queue (`STATUS#…`) | |
| claim_assessments, *_versions, reimbursement_calculations, reimbursement_line_items, risk_indicators, anomaly_findings, validation_results | `CLAIM#id` partition, sort keys `ASSESS#ts`, `CALC#ts`, `LINE#calc#n`, `RISK#code`, `ANOM#…`, `VAL#…` | Replace-on-rerun implemented as delete-then-batch-write guarded by a `run_id` attribute |
| review_tasks, review_decisions | `REVIEW#id`; GSI1 `REVQ#status` sorted by created_at | Reviewer queue = GSI Query |
| appeals | `USER#id` / `APPEAL#id` | |
| conversations, messages, citations | `USER#id` / `CONV#id`; `CONV#id` / `MSG#ts#id` with citations embedded as a list attribute | Citations are only ever read with their message |
| notifications | `USER#id` / `NOTIF#ts#id`; `is_read` as attribute (filter) | Unread count = Query with filter (small N) |
| audit_logs | `AUDIT#yyyy-mm-dd` / `ts#id` + **TTL** (e.g. 365 d) | Admin "latest 100" = Query newest partitions first |
| background_jobs | `JOB#id` + **TTL 30 d** | Polling by id |
| llm_usage | `LLM#yyyy-mm-dd` (+ atomic `STATS#global` counters) | Admin totals become counter reads |
| agent_executions | → **CloudWatch Logs/EMF** (not DynamoDB) | Observability data, not product data |
| evaluation_runs, benchmark_runs | **Drop** | No user-facing feature remains |

## 3. Proposed key design (single main table `claimai-main`)

| Attribute | Use |
|---|---|
| `PK` (S), `SK` (S) | Primary key |
| `GSI1PK`, `GSI1SK` | Lookups by email, reviewer queue (`REVQ#pending`), claims by status |
| `GSI2PK`, `GSI2SK` | Admin user listing (`ALLUSERS` sparse index), policy_version → chunks filter |
| `ttl` (N) | Expire refresh tokens, jobs, audit logs, rate-limit counters |
| `ver` (N) | Optimistic locking (`claims.version` today) via `ConditionExpression` |
| `type` (S) | Entity discriminator |

Billing mode **on-demand** (no capacity planning, no idle charge). Point-in-time recovery: **off by default** (adds cost); enable with a documented decision once data is valuable. Encryption: AWS-owned key by default (no extra charge).

## 4. Access-pattern inventory (from the 50 handlers)

| Pattern | Today | DynamoDB |
|---|---|---|
| Login by email | `WHERE email=` | GSI1 `EMAIL#…` |
| List my claims/documents/policies (newest first, `skip/limit`) | `ORDER BY created_at DESC OFFSET` | Query `USER#id` + `begins_with(SK,'CLAIM#')`, ULID/time-ordered sort keys, **cursor pagination** (`LastEvaluatedKey`) |
| Claim detail aggregate (claim + docs + assessment + calc + lines + risks + anomalies) | ~8 queries | 1–2 Queries on `CLAIM#id` partition (cheaper than today) |
| Dashboard summary (counts, sums by status) | loads user's claims, Python sums | Query user's claims and aggregate in Lambda (same) |
| Admin overview (`COUNT(*)` users/claims/docs/LLM calls/tokens) | SQL counts | Maintained atomic counters in `STATS#global` (updated on create/delete) |
| Admin user list / role change | table scan | GSI2 `ALLUSERS` (sparse) — small N |
| Reviewer queue | `ORDER BY created_at` | GSI1 `REVQ#pending` |
| Retrieval by user (+ policy_version / document filter) | join + filter in SQL, scoring in Python | Query `CHUNKS#user` (+ filter); scoring in Python (unchanged) |
| Duplicate document by `(user_id, sha256)` | indexed lookup | item `HASH#user#sha256` (conditional put) |
| Delete document (cascade pages/fields/chunks) | FK cascade | Query partition + `BatchWriteItem` in worker (delete job) + S3 delete |
| Cross-entity ownership checks | `user_id` column compare | Item's `owner` attribute compared in app code (unchanged semantic) |

## 5. Retrieval / vector strategy — S3 Vectors compatibility

Current algorithm (verified in `retriever.py`): load all of the user's chunks → cosine in Python → Python keyword score → RRF → heuristic blend → top-k.

| Capability | S3 Vectors | Impact |
|---|---|---|
| Dense similarity top-K | ✅ `QueryVectors` | Compatible |
| Metadata filtering (`user_id`, `policy_version_id`, `document_id`) | ✅ filterable metadata, equality/`$in`-style operators | Must carry `user_id` as filterable metadata on **every** vector and *always* filter — a missing filter would be a cross-tenant leak. Enforce in one wrapper; add negative tests |
| Keyword/BM25 leg of hybrid | ❌ not provided | Must come from DynamoDB chunk text — either (a) fetch all user chunks (same as today) or (b) score only the ≤ topK dense candidates, which **drops lexical-only recall** (e.g. policy-number queries) |
| RRF + rerank blend | n/a (app code) | Unchanged |
| Per-query latency | tens–hundreds of ms *(estimate; not measured)* | Adds to chat latency; small vs 8 s LLM |
| Cost | storage $0.06/GB-mo, PUT $0.20/GB, queries $2.50/M + processed-data tiers | Negligible at this scale (corpus < 100 MB) |
| Consistency/limits | topK, filterable-metadata size, index/vector quotas apply | Check current quotas |
| Deletion | `DeleteVectors` by key | Needed in document-delete workflow |

**Decision matrix**

| Option | Behaviour parity | Complexity | Cost | Recommendation |
|---|---|---|---|---|
| **1. Embeddings in DynamoDB + brute force in Lambda (current algorithm)** | Exact | Lowest | Lowest | **Phase 1 default** — per-user corpora are small (tens–hundreds of chunks; ~1.5 KB/vector; whole corpus ≪ 1 MB per query) |
| 2. S3 Vectors dense + DynamoDB keyword on candidates | Slight recall change on lexical queries | Medium | Low | Use only when a single user's corpus grows beyond ~5–10k chunks |
| 3. S3 Vectors dense + full-corpus keyword scan | Exact-ish | Medium-high | Low | Pointless — scan already loads the vectors |

S3 Vectors is therefore **retained as an optional adapter** (`VectorIndex` interface) rather than a day-one dependency. This keeps the ₹500 budget safe and avoids a new-service risk.

## 6. Consistency & atomicity design

- Ingest writes ~60–150 items per document (pages, fields, chunks). Use `BatchWriteItem` (25/batch) with **idempotent keys** and a document-level `processing_status` flip as the commit marker (`processing → completed`); readers ignore documents not `completed`. A retry after partial failure overwrites the same keys.
- Claim assessment results: write with a `run_id`; flip `claim.latest_run_id` last (single conditional update) so readers never see mixed runs.
- Uniqueness (email, file-hash per user): conditional writes on dedicated key items.
- Item-size guard: reject/spill > 350 KB attributes to S3.

## 7. Data migration

Current data is **synthetic test data only**. Plan: no bulk ETL; re-create via the application (and the 14-fixture generator). If real data ever exists: a one-off exporter (SQLAlchemy → JSON Lines → `BatchWriteItem`) and re-embedding (if ONNX parity is not exact).

## 8. Fallbacks if the DynamoDB rewrite is rejected

| Option | Pros | Cons / budget |
|---|---|---|
| Aurora PostgreSQL Serverless v2 with auto-pause (0 ACU) | Keeps SQLAlchemy/Alembic/pgvector, tiny code change | Needs VPC for Lambda ⇒ possible NAT/endpoint charges; resume latency (~15 s); ACU-hour + storage + I/O cost — **likely ₹400–1,500/month depending on active hours, must be priced** |
| External serverless Postgres (e.g. a free-tier provider) | Zero AWS cost, SQL retained | Not AWS; free-tier limits/idle-suspend; data leaves AWS |
| SQLite on EFS/S3 | cheap | EFS requires VPC; single-writer; not suitable |
| Keep local Docker only | ₹0 | No cloud demo |

## 9. Feature impact of the data change

- List endpoints: `skip/limit` → cursor tokens (frontend pagination controls adapt).
- "Latest N" ordering relies on time-sortable IDs (ULID) in sort keys.
- Any future analytics/reporting needing joins would need export (DynamoDB → S3 export) or Athena — out of scope.

## 10. Acceptance criteria

1. Repository contract test-suite (same tests) passes against **SQLAlchemy repo** and **DynamoDB repo** (DynamoDB Local or moto/LocalStack).
2. All existing unit/integration/security tests and the 14-scenario claim suite pass in AWS mode with unchanged expected values (e.g. INR 72,000 case).
3. Cross-user isolation probes (11 IDOR cases) still return 403/404.
4. Document delete leaves **zero** items under its partitions and no S3 objects (verified by script).
5. Retrieval parity: identical top-3 chunk IDs on the 26-query set between Postgres brute-force and DynamoDB brute-force implementations.
6. Item-size and batch-limit tests (400 KB, 25-item batches, 100-item transactions) pass.
