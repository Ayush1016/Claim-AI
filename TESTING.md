# ClaimAI — Testing & Troubleshooting Guide

## 1. Automated Test Suites
Run all unit, integration, and security tests from PowerShell:
```powershell
.\scripts\run_tests.ps1
```
Markers configured in `backend/pyproject.toml`:
- `unit`: Deterministic reimbursement rules, readiness scoring, risk indicators, upload validation, PDF parsing, auth & health.
- `integration`: Full end-to-end REST API lifecycle (registration, policy upload, invoice upload, field correction, LangGraph claim assessment, PDF export, appeal generation, cited chat).
- `security`: Cross-user access isolation (HTTP 403), storage path-traversal blocking, PII redaction, and prompt-injection rejection.

## 2. Common Windows Troubleshooting
- **`WinError 10048` on Port 8000**: Windows Hyper-V / WinNAT frequently reserves port `8000`. ClaimAI defaults to port `8001` (`PORT=8001` in `.env` and `frontend/vite.config.ts`).
- **Vite `ECONNREFUSED` on `/api/v1/*`**: Ensure the FastAPI backend is running (`.\scripts\start_backend.ps1`) alongside `npm run dev`.
- **Celery on Windows**: Standard prefork multiprocessing is unsupported on Windows; `.\scripts\start_worker.ps1` uses `--pool=solo`.
- **Tesseract Not Found**: Native digital PDFs extract text via PyMuPDF without Tesseract. For scanned images/PDFs, install Tesseract OCR for Windows and set `TESSERACT_CMD` in `.env`.
