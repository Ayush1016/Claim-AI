# ClaimAI — Security & Privacy Architecture

## 1. Authentication & Authorization
- **Password Hashing**: `bcrypt` via `passlib`.
- **Tokens**: Short-lived JWT access tokens + rotating SHA-256-hashed refresh tokens stored in `refresh_tokens` with revocation on logout/refresh.
- **RBAC & Object Isolation**: Three roles (`policyholder`, `reviewer`, `admin`). Every document, policy, claim, appeal, conversation, and chunk query enforces `user_id` ownership (`assert_owner_or_privileged`).

## 2. File Upload & Storage Hardening
- Magic-byte signature verification (`%PDF`, PNG, JPEG, TIFF) in addition to extension checks.
- Configurable upload byte cap (`MAX_UPLOAD_SIZE_MB`) and PDF page limit (`MAX_PDF_PAGES`).
- Pillow `MAX_IMAGE_PIXELS` decompression bomb protection.
- Path-traversal protection (`Path.resolve()` prefix enforcement in `LocalStorageBackend`).

## 3. LLM Privacy & Prompt Injection Defenses
- **PII Redaction Preprocessor (`app/security/redaction.py`)**: Automatically redacts Aadhaar numbers, PAN numbers, Indian phone numbers, email addresses, and DOB patterns before sending prompts to OpenRouter when `PRIVACY_REDACT_BEFORE_LLM=true`.
- **Prompt Injection Defense**: Detects instruction-override patterns in user queries and neutralizes `<system>` / `<|im_start|>` control tags in untrusted document chunks.
- **Structured Log Redaction**: `structlog` processor redacts any key matching `password`, `token`, `secret`, `api_key`, or `authorization`.

## 4. Remaining Privacy Limitations
- External LLM inference (OpenRouter) transmits redacted medical/policy context over HTTPS; organizations handling real patient data should review provider data-retention policies or use self-hosted inference.
- ClaimAI does **not** claim formal HIPAA or DPDP Act certification without independent legal/security audit.
