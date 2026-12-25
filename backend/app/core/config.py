"""Typed application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for OpsPilot AI backend."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "OpsPilot AI"
    app_version: str = "0.1.0"
    app_env: Literal["development", "testing", "production"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # CORS (comma-separated in .env)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Security (strict defaults; production must override JWT_SECRET_KEY)
    jwt_secret_key: str = Field(default="dev-only-insecure-secret-change-in-production")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Infrastructure connections
    database_url: str = "postgresql+asyncpg://opspilot:opspilot_dev_password@localhost:5432/opspilot"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "opspilot_chunks"
    redis_url: str = "redis://localhost:6379/0"

    # Object storage & document limits
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = "./var/storage"
    max_upload_size_bytes: int = 25 * 1024 * 1024  # 25 MB

    # RAG & embeddings
    embedding_provider: Literal["gemini", "local_hash"] = "local_hash"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    llm_primary_provider: Literal["ollama", "gemini", "openai", "anthropic"] = "ollama"
    llm_fallback_provider: Literal["ollama", "gemini", "openai", "anthropic", "none"] = "none"
    rag_chunk_size_chars: int = 2000
    rag_chunk_overlap_chars: int = 300
    rag_rrf_k: int = 60
    rag_min_evidence_score: float = 0.012

    # Health check probe timeouts (seconds)
    health_check_timeout_seconds: float = 1.5

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_env(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()
