from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_JWT_DEFAULT = "dev-only-change-me-sentinel-sql-secret-key-2026"
_logger = logging.getLogger("sentinelsql.config")


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Environment & Server
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"
    enable_demo_auth: bool = True
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Security Secrets
    jwt_secret_key: str = _DEV_JWT_DEFAULT
    credentials_encryption_key: str = ""
    jwt_expire_minutes: int = Field(default=480, ge=5, le=10080)
    cookie_secure: bool = False

    # Databases
    state_db_path: str = "./data/sentinelsql_state.db"
    demo_db_path: str = "./data/sentinelsql_demo.db"
    database_url: str = ""
    allowed_db_hosts: str = ""
    allow_private_db_hosts: bool = False
    allowed_llm_hosts: str = ""
    allow_private_llm_hosts: bool = False
    trusted_proxy_ips: str = ""

    # Guardrails & Limits
    max_query_length: int = Field(default=10000, ge=200, le=50000)
    max_result_rows: int = Field(default=500, ge=1, le=1000)
    hard_max_result_rows: int = Field(default=1000, ge=1, le=5000)
    query_timeout_seconds: float = Field(default=5.0, ge=0.2, le=60.0)
    max_correction_attempts: int = Field(default=2, ge=0, le=5)
    high_cost_confirmation_threshold: int = Field(default=60, ge=10, le=100)
    rate_limit_per_minute: int = Field(default=60, ge=1, le=10000)
    query_rate_limit_per_minute: int = Field(default=30, ge=1, le=10000)

    # Caching
    redis_url: str = ""
    cache_ttl_seconds: int = Field(default=120, ge=0, le=3600)

    # LLM Providers
    default_llm_provider: str = "demo"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-latest"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    ollama_host: str = ""
    ollama_model: str = "llama3.1:8b"
    openai_compat_base_url: str = ""
    openai_compat_api_key: str = ""
    openai_compat_model: str = ""
    llm_timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)

    # Runtime-resolved ephemeral Fernet key if none provided in non-prod
    _ephemeral_fernet_key: str = ""

    @model_validator(mode="after")
    def validate_security_defaults(self) -> Settings:
        if self.max_result_rows > self.hard_max_result_rows:
            self.max_result_rows = self.hard_max_result_rows

        if "*" in self.cors_origins_list:
            raise ValueError(
                "Wildcard '*' is forbidden in CORS_ALLOWED_ORIGINS when credentials are enabled."
            )

        if self.app_env in {"production", "staging"}:
            if (
                not self.jwt_secret_key
                or self.jwt_secret_key == _DEV_JWT_DEFAULT
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a unique random secret (>=32 chars) "
                    f"when APP_ENV={self.app_env}."
                )
            if not self.credentials_encryption_key:
                raise ValueError(
                    "CREDENTIALS_ENCRYPTION_KEY must be set to a valid Fernet key "
                    f"when APP_ENV={self.app_env}."
                )
            if self.enable_demo_auth:
                raise ValueError(
                    f"ENABLE_DEMO_AUTH must be false when APP_ENV={self.app_env}."
                )
            if not self.cookie_secure:
                raise ValueError(
                    f"COOKIE_SECURE must be true when APP_ENV={self.app_env}."
                )
            # Verify valid Fernet key format early
            Fernet(self.credentials_encryption_key.encode("utf-8"))
        elif not self.credentials_encryption_key:
            self._ephemeral_fernet_key = Fernet.generate_key().decode("utf-8")
            _logger.warning(
                "CREDENTIALS_ENCRYPTION_KEY not set; generated ephemeral Fernet key for %s mode. "
                "Encrypted custom DSNs will not survive restarts.",
                self.app_env,
            )
        else:
            Fernet(self.credentials_encryption_key.encode("utf-8"))

        return self

    @property
    def effective_encryption_key(self) -> str:
        return self.credentials_encryption_key or self._ephemeral_fernet_key

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def allowed_db_hosts_set(self) -> set[str]:
        return {h.strip().lower() for h in self.allowed_db_hosts.split(",") if h.strip()}

    @property
    def allowed_llm_hosts_set(self) -> set[str]:
        return {h.strip().lower() for h in self.allowed_llm_hosts.split(",") if h.strip()}

    @property
    def trusted_proxy_ips_set(self) -> set[str]:
        return {ip.strip() for ip in self.trusted_proxy_ips.split(",") if ip.strip()}

    @property
    def resolved_state_db_path(self) -> Path:
        return Path(self.state_db_path).resolve()

    @property
    def resolved_demo_db_path(self) -> Path:
        return Path(self.demo_db_path).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
