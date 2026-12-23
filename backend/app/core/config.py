from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Centralized application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "ClaimAI"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_version: str = "0.1.0"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Server
    host: str = "127.0.0.1"
    port: int = 8001
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"

    # Database
    database_url: str = "postgresql+psycopg://claimai:claimai@localhost:5432/claimai"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # Security & Auth
    jwt_secret: str = Field(default="dev-only-insecure-secret-change-in-production-32chars")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    rate_limit_requests_per_minute: int = 120
    auth_rate_limit_requests_per_minute: int = 20

    # Storage
    storage_provider: Literal["local", "s3"] = "local"
    storage_path: str = str(ROOT_DIR / "data" / "documents")
    max_upload_size_mb: int = 25
    max_pdf_pages: int = 150

    # LLM Provider
    llm_provider: Literal["openrouter", "mock"] = "openrouter"
    openrouter_api_key: str = ""
    openrouter_model: str = "nvidia/nemotron-3.5-lightning:free"
    openrouter_fallback_models: str = (
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free,google/gemma-4-31b-it:free,openrouter/free"
    )
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 3
    llm_max_concurrent_requests: int = 2
    llm_daily_request_budget: int = 200
    enable_mock_llm: bool = False
    privacy_redact_before_llm: bool = True

    # Embeddings & RAG
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    retrieval_mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    chunk_size: int = 512
    chunk_overlap: int = 64

    # OCR
    tesseract_cmd: str = "tesseract"

    # Notifications
    email_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    # Observability
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def fallback_model_list(self) -> list[str]:
        return [m.strip() for m in self.openrouter_fallback_models.split(",") if m.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @field_validator("storage_path")
    @classmethod
    def ensure_storage_path(cls, v: str) -> str:
        p = Path(v)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return str(p)

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        if self.app_env == "production":
            if (
                not self.jwt_secret
                or "dev-only-insecure-secret" in self.jwt_secret
                or len(self.jwt_secret) < 32
            ):
                raise ValueError(
                    "A strong non-default JWT_SECRET (>=32 characters) is required when APP_ENV=production."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
