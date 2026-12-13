# ClaimAI — AWS Cost Estimation (ap-south-1, ₹500/month cap)

> **Honesty notes**
> - Free Tier and credits are **excluded** everywhere (as requested).
> - Unit prices were gathered from web summaries of AWS pricing pages on 2026-12-12; I could not open the official pricing pages directly. Items marked ⚠ are *unverified placeholders*. **Re-run the figures in the AWS Pricing Calculator before committing.**
> - Currency: **₹90 / USD is an assumption** (not looked up); India GST **18 %** is assumed on all AWS India invoices. Change the two parameters in §6 and everything rescales.
> - Traffic volumes are assumptions for a portfolio/demo workload; real usage will differ.

## 1. Budget ceiling

₹500 incl. 18 % GST → ₹423.7 pre-tax → **≈ $4.71/month pre-tax** (at ₹90/USD).

## 2. Unit prices used (Mumbai, USD)

| Service | Price | Status |
|---|---|---|
| Lambda arm64 | $0.0000133334 / GB-s; $0.20 / 1M requests | summary-sourced |
| API Gateway HTTP API | $1.00 / 1M (first 300M); billed in 512 KB increments | summary-sourced |
| DynamoDB on-demand | $0.71 / 1M WRU; $0.1425 / 1M RRU; $0.285 / GB-month | summary-sourced |
| S3 Standard | $0.025 / GB-month; PUT $0.0053 / 1k; GET ≈ $0.0004 / 1k ⚠ | partially ⚠ |
| S3 → internet egress | ≈ $0.11 / GB ⚠ | ⚠ |
| S3 Vectors | $0.06 / GB-month; PUT $0.20 / GB; query $2.50 / 1M + processed-data tiers; returned data $0.01 / GB | summary-sourced |
| SQS standard | $0.40 / 1M (64 KB units) | summary-sourced |
| EventBridge Scheduler | $1.00 / 1M invocations | summary-sourced |
| ECR private storage | $0.10 / GB-month | summary-sourced |
| CloudWatch Logs | ingest $0.67 / GB; storage ≈ $0.03 / GB-month | summary-sourced |
| CloudFront (India edge) | ≈ $0.12 / GB + ≈ $0.012 / 10k HTTPS requests ⚠ | ⚠ |
| SSM Parameter Store standard + SecureString | $0 (standard throughput) | summary-sourced |
| CloudWatch alarms | ≈ $0.10 / alarm-month ⚠ | ⚠ |

## 3. Scenario definitions (per month)

| Driver | Idle | Low | Moderate |
|---|---:|---:|---:|
| API requests | 0 | 3,000 | 50,000 |
| Document uploads (≈ 1.5 MB, OCR ≈ 20 s @ 3 GB) | 0 | 40 | 600 |
| Chat questions (≈ 12 s Lambda wait @ 1 GB) | 0 | 100 | 1,500 |
| Claim assessments (≈ 45 s @ 2 GB) | 0 | 30 | 400 |
| Site visits (≈ 0.3 MB each via CloudFront) | 0 | 200 | 3,000 |
| Stored documents (cumulative) | 0.1 GB | 0.1 GB | 5 GB |
| Doc downloads (egress) | 0 | 0.1 GB | 3 GB |
| Avg API Lambda GB-s / request | – | 0.35 | 0.35 (includes amortized cold-start init) |

## 4. Itemised monthly cost (USD, pre-tax)

| Line item | Idle | Low | Moderate | Calculation basis |
|---|---:|---:|---:|---|
| API Lambda compute + requests | 0.00 | 0.015 | 0.243 | 50k × 0.35 GB-s × $1.33e-5 + $0.01 |
| API Gateway | 0.00 | 0.003 | 0.050 | requests × $1/M |
| Worker Lambda – OCR/ingest | 0.00 | 0.032 | 0.480 | 600 × 20 s × 3 GB = 36,000 GB-s |
| Chat Lambda (LLM wait is billed) | 0.00 | 0.016 | 0.240 | 1,500 × 12 s × 1 GB |
| Assessment Lambda | 0.00 | 0.036 | 0.480 | 400 × 45 s × 2 GB |
| DynamoDB (writes+reads+storage) | 0.014 | 0.024 | 0.240 | ~80k WRU, ~300k RRU, 0.5 GB |
| S3 storage + requests | 0.003 | 0.011 | 0.135 | 5 GB + PUT/GET |
| S3 egress (document previews/downloads) | 0.00 | 0.01 | 0.330 | 3 GB ⚠ |
| CloudFront (web + `/api` pass-through) | 0.00 | 0.01 | 0.110 | 0.9 GB ⚠ |
| SQS | 0.00 | 0.001 | 0.001 | ≈ 2k messages |
| EventBridge Scheduler + scheduler Lambda | 0.00 | 0.001 | 0.001 | 30 runs |
| CloudWatch Logs (7-day retention) | 0.00 | 0.013 | 0.170 | ~0.25 GB ingested at moderate |
| CloudWatch alarms (3) | 0.30 | 0.30 | 0.30 | ⚠ budget + error + DLQ alarms |
| ECR (2 images, ~1.7 GB compressed, keep 3 tags) | 0.17 | 0.17 | 0.17 | lifecycle policy mandatory |
| S3 Vectors (only if enabled) | 0.00 | 0.00 | 0.010 | storage < 0.1 GB |
| SSM Parameter Store | 0.00 | 0.00 | 0.00 | standard tier |
| **Total (USD)** | **≈ 0.49** | **≈ 0.65** | **≈ 2.96** | |

## 5. Result in INR (₹90/USD, +18 % GST)

| Scenario | USD pre-tax | ₹ pre-tax | **₹ incl. GST** | Headroom vs ₹500 |
|---|---:|---:|---:|---:|
| Idle | 0.49 | 44 | **≈ ₹52** | 90 % |
| Low traffic | 0.65 | 59 | **≈ ₹69** | 86 % |
| Moderate traffic | 2.96 | 266 | **≈ ₹314** | 37 % |
| Moderate × 1.5 (pessimistic: slower OCR, more log volume, cold-start init) | 4.44 | 400 | **≈ ₹472** | 6 % |

**Break-even:** the budget is exhausted at roughly **1.6× the "moderate" load** (≈ 80k API requests, ≈ 950 uploads, ≈ 2,400 chat answers, ≈ 640 assessments per month).

## 6. Sensitivity (what moves the bill)

| Driver | Effect | Control |
|---|---|---|
| Free-LLM latency (billed Lambda wait) | 2× slower LLM ⇒ +₹40–60 at moderate | Lambda timeouts, async model fallback, cap concurrency |
| OCR duration / memory | Worker is ~35 % of compute | Benchmark 2,048 vs 3,008 MB; page caps |
| Log volume | $0.67/GB; verbose DEBUG could add ₹30+ | INFO only, sampled access logs, 7-day retention |
| Egress (S3 + CloudFront) | ~$0.11–0.12/GB | Short presigned URLs, no public sharing, PDF preview cached in browser |
| Exchange rate ±₹10 | ±11 % | Parameter |
| GST 18 % | fixed | Parameter |
| ECR image sprawl | each extra GB = ₹12/mo | Lifecycle: keep last 3 images |

## 7. Costs deliberately **avoided** (each alone would break ₹500)

| Item | Approx. cost | Decision |
|---|---|---|
| NAT Gateway | ≈ $40+/month | Lambda **not** in a VPC |
| Interface VPC endpoints | ≈ $7+/endpoint/AZ/month | none |
| AWS WAF | ≈ $5/ACL + rules + requests | not used; use API Gateway throttling + CloudFront headers |
| KMS customer-managed key | $1/key/month + API calls | use SSE-S3 / AWS-owned keys |
| Secrets Manager | $0.40/secret/month | use SSM SecureString |
| Provisioned concurrency | hourly per GB | not used |
| X-Ray, Lambda@Edge, Route 53 hosted zone ($0.50) | small but unnecessary | default CloudFront domain |
| DynamoDB PITR / backups | per-GB continuous | optional, enable only after cost review |
| Aurora / RDS / ElastiCache / OpenSearch | ≥ ₹1,000/month typical | not used |

## 8. Cost controls (design)

1. AWS Budget at ₹300 (60 %), ₹400 (80 %), ₹500 (100 %) with email notifications (verify number of free budgets; ≥ 2 are normally free) + Cost Anomaly Detection.
2. CloudWatch billing alarm (us-east-1 metric) as second line of defence.
3. Lambda **reserved concurrency** caps: api ≤ 10, worker ≤ 2 (bounds worst-case spend and DynamoDB burst).
4. API Gateway stage throttle (e.g. 10 rps steady / 20 burst; login 2 rps).
5. SQS `maxReceiveCount = 3` + DLQ; visibility timeout ≥ 6× worker timeout; no infinite retry loops.
6. Per-user daily quotas stored in DynamoDB (uploads, chats, assessments) + global daily LLM budget (replacing in-memory tracker).
7. S3 lifecycle: abort incomplete multipart after 1 day; expire `uploads/` quarantine after 1 day; ECR lifecycle keep 3.
8. CloudWatch log retention = 7 days on every log group (set in IaC; default is *never expire*).
9. Tag everything `app=claimai`; Cost Explorer filter by tag.
10. Documented teardown script (delete stacks) — "kill switch" if bill trends above ₹450.

## 9. If ₹500 cannot be met — alternatives (ranked)

| # | Alternative | Est. monthly cost | Trade-off |
|---|---|---|---|
| 1 | **Keep the proposed design but cap features**: chat/assess quotas, drop CloudFront `/api` pass-through (direct HTTP API + CORS), keep logs at WARN | ₹250–350 at moderate | Slightly tighter UX limits |
| 2 | Move OCR to scale-to-zero only on demand (already) and cap pages to 30 | −₹60 | Large scans rejected |
| 3 | Frontend on S3+CloudFront, **backend stays local/Compose** (demo with tunnel) | ≈ ₹10–30 | Not a real cloud backend |
| 4 | Single small always-on instance (Lightsail/EC2 t4g.small) running the existing Compose stack | ≥ ₹900–1,200 (⚠ unverified) | Exceeds budget; not serverless |
| 5 | Aurora Serverless v2 (pause) instead of DynamoDB | ₹400–1,500 (⚠) | Keeps SQL; needs VPC ⇒ endpoint/NAT risk |
| 6 | External free serverless Postgres + AWS Lambda | ₹100–200 AWS + ₹0 DB | Data leaves AWS; free-tier terms |

## 10. Acceptance criteria

- 30-day dry-run bill (or Cost Explorer after 7 days × scaling) ≤ ₹350 under the moderate script.
- Budget/anomaly alarms verified by a test notification before go-live.
- Every CloudWatch log group has retention ≤ 14 days; every S3 bucket has the lifecycle rules above; ECR has a lifecycle policy (checked by an IaC lint rule).
- Cost model spreadsheet updated with measured GB-s from the load test (Phase 7) and compared with this estimate (±30 %).
