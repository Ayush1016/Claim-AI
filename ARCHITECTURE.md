# ClaimAI — System Architecture & Future AWS ECS Readiness

## 1. Local Modular Monolith Architecture

```mermaid
flowchart TD
    UI["React + TypeScript + Vite Frontend (Port 5173)"] -->|"/api/v1/*"| API["FastAPI Stateless Backend (Port 8001)"]
    API --> AUTH["JWT Auth + RBAC + Ownership Guard"]
    API --> DOC["Document Intelligence (PyMuPDF + pdfplumber + OpenCV + Tesseract)"]
    API --> RAG["3-Mode RAG (Dense / Hybrid RRF / Rerank)"]
    API --> LG["LangGraph Claim Workflow"]
    LG --> DEC["Deterministic Decimal Reimbursement Engine"]
    LG --> ANOM["Hybrid Anomaly Detector (Rules + Isolation Forest)"]
    LG --> LLM["LLM Abstraction + PII Redactor + Circuit Breaker"]
    LLM --> OR["OpenRouter Free-Tier API / Mock Provider"]
    API --> DB[("PostgreSQL + pgvector / Local SQLite")]
    API --> ST[("Abstract Storage Interface -> Local Filesystem")]
    API --> REDIS[("Redis Cache & Broker")]
    REDIS --> CELERY["Celery Worker (--pool=solo on Windows) & Beat"]
```

## 2. Future Cloud Migration Architecture (Documented Only — Not Provisioned)

Per strict Phase 1–9 scope, **no Dockerfiles or AWS resources have been created**. The codebase is designed for seamless lift-and-shift to AWS ECS Fargate:

- **Compute**: Stateless FastAPI containers behind an Application Load Balancer (ALB) on AWS ECS Fargate; separate ECS Fargate services for Celery `documents` and `ai` queues.
- **Storage**: Swap `LocalStorageBackend` (`app/storage/local.py`) with an `S3StorageBackend` implementing `StorageBackend` (`app/storage/base.py`) via `STORAGE_PROVIDER=s3`.
- **Database**: Point `DATABASE_URL` to **Amazon RDS for PostgreSQL** with `pgvector` enabled.
- **Cache & Queues**: Point `REDIS_URL` and `CELERY_BROKER_URL` to **Amazon ElastiCache (Redis)**.
- **Secrets**: Inject `JWT_SECRET` and `OPENROUTER_API_KEY` from **AWS Secrets Manager** into ECS task definitions.
- **Observability**: Export structured `structlog` JSON stdout to **Amazon CloudWatch Logs** and Prometheus `/api/v1/metrics` / OpenTelemetry spans via AWS Distro for OpenTelemetry (ADOT).
