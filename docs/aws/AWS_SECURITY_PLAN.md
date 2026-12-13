# ClaimAI — AWS Security Plan

> Design-level plan. No claim of HIPAA / DPDP Act / any regulatory compliance is made or implied; formal assessment would be required. Credentials are never placed in the repository, docs, logs, or images.

## 1. Threat model (summary)

| Asset | Threat | Primary controls |
|---|---|---|
| Medical/insurance documents (S3) | Public exposure, cross-user read, malicious upload | Private bucket, presigned URLs bound to user prefix, worker-side validation/quarantine, SSE |
| Per-user data (DynamoDB) | IDOR, injection of keys | App-level ownership checks (unchanged), key construction from authenticated `sub` only |
| JWT secret, OpenRouter key | Leak via logs/env/repo | SSM SecureString, not in env/images, redacted logging |
| LLM pipeline | Prompt injection, PII to third party | Existing redaction + 7 injection regexes (4/4 adversarial blocked), untrusted-text wrapping |
| Cost/availability | Abuse, denial-of-wallet | Throttling, reserved concurrency, quotas, budgets |
| Supply chain | Vulnerable wheels/base image | `pip-audit`, ECR image scanning, pinned versions |

## 2. Identity & IAM (least privilege, one role per function)

| Role | Allowed actions (resource-scoped, no `*` resources) |
|---|---|
| `claimai-api-role` | `dynamodb:GetItem/PutItem/UpdateItem/DeleteItem/Query/BatchGetItem/BatchWriteItem/TransactWriteItems` on `claimai-main` and its indexes; `s3:PutObject` (presign) on `documents/uploads/*`, `s3:GetObject` on `documents/*`, `s3:DeleteObject` on `documents/*`; `sqs:SendMessage` on jobs-queue; `ssm:GetParameter` on `/claimai/prod/*`; `logs:CreateLogStream/PutLogEvents` on its own log group |
| `claimai-worker-role` | Same DynamoDB subset; `s3:GetObject/PutObject/DeleteObject` on `documents/*` and `uploads/*`; `sqs:ReceiveMessage/DeleteMessage/GetQueueAttributes` on ingest+jobs queues; `ssm:GetParameter`; logs |
| `claimai-scheduler-role` | DynamoDB `Query/PutItem` on notification keys; logs |
| EventBridge Scheduler execution role | `lambda:InvokeFunction` on the scheduler function only |
| S3 → SQS | Queue resource policy allowing `s3.amazonaws.com` with `aws:SourceArn` = bucket and `aws:SourceAccount` |
| CI/CD deploy role | Assumed via **GitHub OIDC** or IAM Identity Center; permissions limited to `claimai-*` resources; no long-lived access keys; MFA on any human admin; root account unused with MFA |

Additional rules: IAM Access Analyzer enabled (free), permission boundary on deploy role, no `iam:PassRole` wildcards, no inline credentials anywhere.

## 3. Data protection

| Layer | Control |
|---|---|
| In transit | CloudFront viewer policy `redirect-to-https`, TLS ≥ 1.2; API Gateway HTTPS only; S3 bucket policy `Deny` when `aws:SecureTransport=false` |
| At rest – S3 | Default encryption **SSE-S3** (no KMS cost); Block Public Access (all four) at account and bucket level; Object Ownership = bucket owner enforced; versioning **off** for documents (cost) but on for web assets optional |
| At rest – DynamoDB | AWS-owned key (default); sensitive free-text fields already redacted before external LLM calls |
| Secrets | SSM Parameter Store **SecureString**, standard tier (uses AWS managed `aws/ssm` key, no per-secret fee); read at cold start, cached in memory, never logged. Rotation is manual (document runbook; JWT rotation invalidates sessions) |
| Backups | Off by default for cost; optional DynamoDB PITR switch documented |
| Deletion | User-initiated delete removes S3 object + all DynamoDB items under `DOC#id` (worker job) and reports completion; S3 lifecycle expires `uploads/` after 1 day |
| Retention | Audit logs TTL 365 d, jobs 30 d, refresh tokens at expiry, CloudWatch logs 7 d |

## 4. Secure document storage with presigned URLs

**Upload (presigned POST, not presigned PUT, so constraints are enforced by S3):**
- Issued only after JWT validation; key `uploads/{user_id}/{doc_id}` generated **server-side** (client never chooses the key; filename stored as metadata after `basename` sanitisation).
- Policy conditions: `content-length-range 1…26,214,400`, exact `Content-Type` (pdf/png/jpeg/tiff), `key` equality, `x-amz-server-side-encryption`, expiry **5 minutes**.
- Browser uploads straight to S3 (bucket CORS: only the CloudFront origin, `POST`, no wildcard).
- S3 event → SQS → worker: the worker is the trust boundary — it re-validates magic bytes, size, decompression-bomb pixel limit, PDF page count, hash/dedupe; invalid files are deleted and the document marked `failed` with a safe message. Valid files are copied to `documents/{user_id}/{doc_id}.ext`.
- Malware scanning: not included (cost); documented residual risk. Files are never executed or served inline from a shared origin.

**Download / preview (presigned GET):**
- `GET /documents/{id}/file-url` authorises owner/reviewer/admin exactly like today's `assert_owner_or_privileged`, then returns a **60-second** URL with `ResponseContentDisposition` and `ResponseContentType` forced from stored MIME.
- URLs are never logged; response headers from API set `Cache-Control: no-store`.
- Signed by the Lambda role's short-lived credentials → URL validity is also capped by the role session token expiry.

## 5. API & edge security

| Control | Setting |
|---|---|
| Authentication | Existing HS256 JWT (access 30 min / refresh 7 d, rotation, revocation) kept; secret in SSM. HTTP API's native JWT authorizer needs an OIDC issuer, so auth stays in-app |
| Authorisation | Existing RBAC + object-level checks; conflict-of-interest rule for reviewers preserved |
| Throttling | Stage default ≈ 10 rps / burst 20; `/auth/login` & `/auth/register` route throttle ≈ 2 rps; plus DynamoDB sliding-window counters per user/IP (`ttl`) because in-memory limiter is ineffective on Lambda |
| CORS | Same-origin through CloudFront; if direct API Gateway: allow only the CloudFront domain |
| Security headers | CloudFront **response headers policy**: HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, restrictive CSP (fixes gap found in local Nginx) |
| Input | Pydantic validation retained; 6 MB/10 MB payload limits; uploads never traverse the API |
| Logging | structlog JSON → CloudWatch; no tokens, document text, or PII; presigned URLs and `Authorization` stripped; EMF metrics for counts only |
| LLM | `redact_pii` before OpenRouter (Aadhaar/PAN/phone/email/DOB); injection detector on queries *and* retrieved excerpts; never send raw documents; free-model data-handling limits documented to users |
| Account | Separate AWS account/OU if possible; billing alerts; CloudTrail management events (1 free trail copy — verify) |

## 6. Cost-protection as a security control (denial-of-wallet)

Reserved concurrency (api 10 / worker 2), API throttles, per-user daily quotas (uploads, chats, assessments), global daily LLM request budget in DynamoDB, SQS DLQ + `maxReceiveCount=3`, Budgets + anomaly detection, S3 size cap 25 MB, PDF pages ≤ 60.

## 7. Security testing plan (re-using existing suites)

| Test | Source | AWS-specific addition |
|---|---|---|
| 11-case IDOR matrix, JWT `alg:none`/forged, SQLi, XSS, path traversal, CORS | `run_security_and_perf_suite.py`, `tests/security` | Run through CloudFront URL |
| Prompt-injection (4/4 + 32-case set) | existing | Also test injected text inside uploaded PDFs |
| Presigned URL abuse | new | Wrong key, oversize, wrong content-type, expired URL, cross-user key reuse, replay after delete |
| IAM | new | `iam simulate-principal-policy` for each role; Access Analyzer zero findings |
| S3 | new | Public access probes return 403; non-TLS request denied |
| Secrets | new | Grep CloudWatch logs and Lambda env for key patterns = 0 hits |
| Dependency scan | existing tools | `pip-audit`, ECR scan-on-push, Bandit |

## 8. Residual risks (documented, not solved)

1. OpenRouter free models are third-party; text leaves AWS after redaction.
2. No malware scanning of uploads (cost).
3. Manual secret rotation.
4. No WAF — bot/L7 attacks are only throttled.
5. Single-region, no PITR by default (durability depends on DynamoDB/S3 SLAs).

## 9. Acceptance criteria

- Access Analyzer: 0 public/cross-account findings; IAM policy review shows no `Resource: "*"` except `logs:CreateLogGroup`-style unavoidable cases.
- Presigned-URL abuse suite 100 % rejected; IDOR matrix 11/11 denied via CloudFront.
- No secrets in repo, Lambda env, images (`docker history`/`trufflehog`-style scan), or logs.
- Security headers present on `/` and `/api/*` responses (verified by script).
