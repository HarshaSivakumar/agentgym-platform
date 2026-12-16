# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Application configuration loaded from environment variables.
All settings mirror DIRECTORY_CLIENT_* env-var names used by the agntcy-dir SDK.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Maps the full set of DIRECTORY_CLIENT_* environment variables plus
    application-level settings for the FastAPI / Uvicorn server.
    """

    model_config = SettingsConfigDict(
        env_prefix="",          # we use explicit aliases below
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Directory client
    # ------------------------------------------------------------------ #
    server_address: str = Field(
        default="localhost:8888",
        alias="DIRECTORY_CLIENT_SERVER_ADDRESS",
        description="gRPC endpoint of the Directory server (host:port).",
    )

    auth_mode: str = Field(
        default="insecure",
        alias="DIRECTORY_CLIENT_AUTH_MODE",
        description="Authentication mode: insecure | tls | x509 | jwt | oidc.",
    )

    dirctl_path: str | None = Field(
        default=None,
        alias="DIRCTL_PATH",
        description="Absolute path to the dirctl binary (signing only).",
    )

    # TLS / mTLS
    tls_ca_file: str | None = Field(default=None, alias="DIRECTORY_CLIENT_TLS_CA_FILE")
    tls_cert_file: str | None = Field(default=None, alias="DIRECTORY_CLIENT_TLS_CERT_FILE")
    tls_key_file: str | None = Field(default=None, alias="DIRECTORY_CLIENT_TLS_KEY_FILE")

    # SPIFFE
    spiffe_socket_path: str | None = Field(
        default=None, alias="DIRECTORY_CLIENT_SPIFFE_SOCKET_PATH"
    )
    jwt_audience: str | None = Field(
        default=None, alias="DIRECTORY_CLIENT_JWT_AUDIENCE"
    )

    # OIDC / PKCE
    oidc_issuer: str | None = Field(default=None, alias="DIRECTORY_CLIENT_OIDC_ISSUER")
    oidc_client_id: str | None = Field(
        default=None, alias="DIRECTORY_CLIENT_OIDC_CLIENT_ID"
    )
    oidc_client_secret: str | None = Field(
        default=None, alias="DIRECTORY_CLIENT_OIDC_CLIENT_SECRET"
    )
    oidc_redirect_uri: str | None = Field(
        default=None, alias="DIRECTORY_CLIENT_OIDC_REDIRECT_URI"
    )
    oidc_scopes: str | None = Field(
        default=None, alias="DIRECTORY_CLIENT_OIDC_SCOPES"
    )
    auth_token: str | None = Field(
        default=None, alias="DIRECTORY_CLIENT_AUTH_TOKEN"
    )

    # TLS server name override and skip-verify (OIDC HTTPS only)
    tls_server_name: str | None = Field(default=None, alias="DIRECTORY_CLIENT_TLS_SERVER_NAME")
    tls_skip_verify: bool = Field(default=False, alias="DIRECTORY_CLIENT_TLS_SKIP_VERIFY")

    # ------------------------------------------------------------------ #
    # Microsoft Azure AI Foundry sync
    # ------------------------------------------------------------------ #

    # Azure AI Foundry project endpoint URL
    # e.g. https://<resource>.services.ai.azure.com/api/projects/<project>
    foundry_project_endpoint: str | None = Field(
        default=None,
        alias="FOUNDRY_PROJECT_ENDPOINT",
        description="Azure AI Foundry project endpoint URL.",
    )

    # Auth mode for Azure: "default" (DefaultAzureCredential) | "client_secret" | "token"
    foundry_auth_mode: str = Field(
        default="default",
        alias="FOUNDRY_AUTH_MODE",
        description=(
            "Azure credential type: "
            "default (DefaultAzureCredential) | "
            "client_secret (service principal) | "
            "token (pre-issued access token)."
        ),
    )

    # Service principal credentials (used when foundry_auth_mode=client_secret)
    foundry_tenant_id: str | None = Field(default=None, alias="FOUNDRY_TENANT_ID")
    foundry_client_id: str | None = Field(default=None, alias="FOUNDRY_CLIENT_ID")
    foundry_client_secret: str | None = Field(default=None, alias="FOUNDRY_CLIENT_SECRET")

    # Pre-issued token (used when foundry_auth_mode=token)
    foundry_access_token: str | None = Field(default=None, alias="FOUNDRY_ACCESS_TOKEN")

    # Auto-sync settings
    foundry_auto_sync_enabled: bool = Field(
        default=True,
        alias="FOUNDRY_AUTO_SYNC_ENABLED",
        description="Start auto-sync on application startup when Foundry is configured.",
    )
    foundry_sync_interval_minutes: int = Field(
        default=30,
        alias="FOUNDRY_SYNC_INTERVAL_MINUTES",
        description="Legacy auto-sync interval in minutes (used only if FOUNDRY_SYNC_INTERVAL_SECONDS is not set and minutes is explicitly configured).",
    )
    foundry_sync_interval_seconds: int = Field(
        default=30,
        alias="FOUNDRY_SYNC_INTERVAL_SECONDS",
        description="Auto-sync interval in seconds for keeping the app directly synced with Foundry.",
    )
    foundry_direct_sync_enabled: bool = Field(
        default=True,
        alias="FOUNDRY_DIRECT_SYNC_ENABLED",
        description="Automatically reconcile Directory on read/search/routing requests when stale.",
    )
    foundry_direct_sync_ttl_seconds: int = Field(
        default=5,
        alias="FOUNDRY_DIRECT_SYNC_TTL_SECONDS",
        description="Minimum seconds between on-demand direct-sync reconciliations.",
    )
    foundry_publish_to_routing: bool = Field(
        default=True,
        alias="FOUNDRY_PUBLISH_TO_ROUTING",
        description="Publish synced records to the routing layer.",
    )

    @property
    def effective_foundry_sync_interval_seconds(self) -> int:
        """Resolve sync interval in seconds, honoring explicit seconds or minutes overrides."""
        if "foundry_sync_interval_seconds" in self.model_fields_set:
            return max(5, int(self.foundry_sync_interval_seconds))
        if "foundry_sync_interval_minutes" in self.model_fields_set:
            return max(5, int(self.foundry_sync_interval_minutes) * 60)
        return max(5, int(self.foundry_sync_interval_seconds))

    # ------------------------------------------------------------------ #
    # PostgreSQL Database
    # ------------------------------------------------------------------ #
    database_url: str | None = Field(
        default=None,
        alias="DATABASE_URL",
        description="Full PostgreSQL connection URL (e.g. postgresql+psycopg://user:pass@host:5432/dbname).",
    )
    postgres_host: str | None = Field(default=None, alias="POSTGRES_HOST")
    postgres_port: int | None = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str | None = Field(default=None, alias="POSTGRES_DB")
    postgres_user: str | None = Field(default=None, alias="POSTGRES_USER")
    postgres_password: str | None = Field(default=None, alias="POSTGRES_PASSWORD")
    postgres_sslmode: str | None = Field(default=None, alias="POSTGRES_SSLMODE")

    # ------------------------------------------------------------------ #
    # Redis Cache & Ledger
    # ------------------------------------------------------------------ #
    redis_url: str | None = Field(
        default=None,
        alias="REDIS_URL",
        description="Full Redis connection URL (e.g. redis://:password@host:6379/0 or rediss:// for TLS).",
    )
    redis_host: str | None = Field(default=None, alias="REDIS_HOST")
    redis_port: int | None = Field(default=6379, alias="REDIS_PORT")
    redis_password: str | None = Field(default=None, alias="REDIS_PASSWORD")
    redis_db: int = Field(default=0, alias="REDIS_DB")
    redis_ssl: bool = Field(default=False, alias="REDIS_SSL")

    @property
    def effective_database_url(self) -> str | None:
        """Resolve and format PostgreSQL connection URL using psycopg driver."""
        if self.database_url:
            url = self.database_url
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+psycopg://", 1)
            elif url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+psycopg://", 1)
            return url
        if self.postgres_host and self.postgres_db and self.postgres_user:
            pwd = f":{self.postgres_password}" if self.postgres_password else ""
            port = f":{self.postgres_port}" if self.postgres_port else ":5432"
            return f"postgresql+psycopg://{self.postgres_user}{pwd}@{self.postgres_host}{port}/{self.postgres_db}"
        return None

    @property
    def effective_redis_url(self) -> str | None:
        """Resolve Redis connection URL from parameters."""
        if self.redis_url:
            return self.redis_url
        if self.redis_host:
            auth = f":{self.redis_password}@" if self.redis_password else ""
            port = self.redis_port or 6379
            scheme = "rediss" if self.redis_ssl else "redis"
            return f"{scheme}://{auth}{self.redis_host}:{port}/{self.redis_db}"
        return None

    # ------------------------------------------------------------------ #
    # Observability & Evaluation (OpenTelemetry, ClickHouse, AGNTCY Observe)
    # ------------------------------------------------------------------ #
    otlp_http_endpoint: str = Field(
        default="http://localhost:4318",
        alias="OTLP_HTTP_ENDPOINT",
        description="OpenTelemetry OTLP HTTP collector endpoint (e.g. http://localhost:4318).",
    )
    observe_app_name: str = Field(
        default="agntcy-mas-directory",
        alias="OBSERVE_APP_NAME",
        description="Application name registered in observability traces.",
    )
    observe_enabled: bool = Field(
        default=True,
        alias="OBSERVE_ENABLED",
        description="Enable multi-agent system execution tracing and telemetry collection.",
    )
    clickhouse_endpoint: str = Field(
        default="http://localhost:8123",
        alias="CLICKHOUSE_ENDPOINT",
        description="ClickHouse database HTTP endpoint for OTel long-term storage and analytical queries.",
    )
    evaluation_enabled: bool = Field(
        default=True,
        alias="EVALUATION_ENABLED",
        description="Enable automated MAS evaluation metric computation.",
    )

    # ------------------------------------------------------------------ #
    # Enterprise Security & Production Operations
    # ------------------------------------------------------------------ #
    environment: str = Field(
        default="production",
        alias="ENVIRONMENT",
        description="Environment name: production | staging | development.",
    )
    api_key: str | None = Field(
        default=None,
        alias="API_KEY",
        description="Master enterprise API key for securing HTTP endpoints.",
    )
    api_key_enabled: bool = Field(
        default=False,
        alias="API_KEY_ENABLED",
        description="Enforce X-API-Key or Bearer token header validation.",
    )
    cors_allowed_origins: str = Field(
        default="*",
        alias="CORS_ALLOWED_ORIGINS",
        description="Comma-separated list of allowed origins or '*' for open CORS.",
    )
    rate_limit_per_minute: int = Field(
        default=600,
        alias="RATE_LIMIT_PER_MINUTE",
        description="Maximum requests per client IP per minute.",
    )
    db_pool_size: int = Field(
        default=10,
        alias="DB_POOL_SIZE",
        description="PostgreSQL SQLAlchemy connection pool size.",
    )
    db_max_overflow: int = Field(
        default=20,
        alias="DB_MAX_OVERFLOW",
        description="PostgreSQL SQLAlchemy maximum connection pool overflow.",
    )
    db_pool_timeout: int = Field(
        default=30,
        alias="DB_POOL_TIMEOUT",
        description="PostgreSQL SQLAlchemy connection timeout in seconds.",
    )

    # ------------------------------------------------------------------ #
    # AgentGym Enterprise Evaluation & Prompt Optimization
    # ------------------------------------------------------------------ #
    agentgym_enabled: bool = Field(
        default=True,
        alias="AGENTGYM_ENABLED",
        description="Enable AgentGym Enterprise evaluation and prompt optimization integration.",
    )
    agentgym_base_url: str = Field(
        default="http://127.0.0.1:36020",
        alias="AGENTGYM_BASE_URL",
        description="Base URL of the AgentGym Enterprise server.",
    )
    agentgym_api_key: str | None = Field(
        default=None,
        alias="AGENTGYM_API_KEY",
        description="Optional API key sent when calling AgentGym Enterprise endpoints.",
    )
    agentgym_timeout_seconds: float = Field(
        default=30.0,
        alias="AGENTGYM_TIMEOUT_SECONDS",
        description="HTTP request timeout in seconds for AgentGym Enterprise API calls.",
    )
    agentgym_pass_threshold: float = Field(
        default=0.75,
        alias="AGENTGYM_PASS_THRESHOLD",
        description="Minimum pass ratio (0.0-1.0) required for an AgentGym evaluation to pass.",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a list."""
        if not self.cors_allowed_origins or self.cors_allowed_origins.strip() == "*":
            return ["*"]
        return [orig.strip() for orig in self.cors_allowed_origins.split(",") if orig.strip()]

    # ------------------------------------------------------------------ #
    # FastAPI / Uvicorn
    # ------------------------------------------------------------------ #
    app_title: str = "Agntcy Directory Service"
    app_description: str = (
        "REST API wrapping the agntcy-dir SDK — store, search, routing, naming, "
        "events, and signing."
    )
    app_version: str = "1.0.0"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings singleton."""
    return Settings()
