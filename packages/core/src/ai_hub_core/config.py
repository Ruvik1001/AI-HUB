from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class HubMode(str, Enum):
    DEDICATED = "dedicated"
    SHARED = "shared"


class BudgetConfig(BaseModel):
    daily_usd: float = 5.0
    monthly_usd: float = 80.0
    hub_monthly_usd: float = 300.0
    project_monthly_usd: float | None = None  # optional hard stop per project
    soft_alert_pct: float = 0.7
    hard_alert_pct: float = 0.9
    max_output_tokens: int = 8192
    max_concurrent_per_user: int = 4


class SeedUser(BaseModel):
    email: str
    password_env: str = "SEED_OWNER_PASSWORD"
    role: str = "member"
    display_name: str | None = None


class HubConfig(BaseModel):
    hub_id: str = "dev"
    mode: HubMode = HubMode.DEDICATED
    display_name: str = "AI Hub"
    domain: str | None = None
    default_session_mode: str = "ask"
    default_model_tier: str = "cheap"
    budgets: BudgetConfig = Field(default_factory=BudgetConfig)
    seed_owner_email: str | None = None
    seed_users: list[SeedUser] = Field(default_factory=list)
    operator_roles: list[str] = Field(default_factory=lambda: ["owner"])
    telegram_allowed_user_ids: list[str] = Field(default_factory=list)
    features: dict[str, bool] = Field(
        default_factory=lambda: {
            "telegram": False,
            "voice": True,
            "operator_mode": True,
            "vscode_bridge": True,
        }
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    hub_id: str = "dev"
    hub_mode: HubMode = HubMode.DEDICATED
    # Shared multi-tenant DB is unsupported unless AIHUB_ALLOW_SHARED_MULTI_TENANT=1 (lab only).
    # Prefer aihub_app (NOSUPERUSER) so RLS applies; use aihub only for DDL/migrate.
    database_url: str = "postgresql+asyncpg://aihub_app:aihub@localhost:5432/aihub"
    # When true (default in production profile), refuse start if DSN role is not aihub_app.
    enforce_app_db_role: bool = True
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me-in-production-please-use-long-secret"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    refresh_token_days: int = 14
    litellm_base_url: str = "http://localhost:4000"
    litellm_api_key: str = "sk-litellm-local"
    # Direct provider gateways (OpenAI-compatible); preferred over LiteLLM when set
    routerai_api_key: str = ""
    routerai_base_url: str = "https://routerai.ru/api/v1"
    qcode_api_key: str = ""
    qcode_base_url: str = "https://api.qcode.cc/openai/v1"
    llm_mock: bool = False
    hub_config_path: str | None = None
    cors_origins: str = "http://localhost:3000"
    telegram_allowed_user_ids: str = ""  # comma-separated; also from hub.yaml
    # Process execution: production = container sandbox only for MCP STDIO (fail closed).
    # Override with AIHUB_EXECUTION_PROFILE=dev|test for local; trusted host needs
    # AIHUB_MCP_STDIO_TRUSTED_HOST=1 as well.
    execution_profile: str = "production"
    mcp_stdio_trusted_host: bool = False

    def load_hub_config(self) -> HubConfig:
        path = Path(self.hub_config_path) if self.hub_config_path else None
        if path and path.exists():
            data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            cfg = HubConfig.model_validate(data)
            return cfg
        return HubConfig(hub_id=self.hub_id, mode=self.hub_mode)


def get_settings() -> Settings:
    return Settings()
