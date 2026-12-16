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
    soft_alert_pct: float = 0.7
    hard_alert_pct: float = 0.9


class HubConfig(BaseModel):
    hub_id: str = "dev"
    mode: HubMode = HubMode.DEDICATED
    display_name: str = "AI Hub"
    domain: str | None = None
    default_session_mode: str = "ask"
    default_model_tier: str = "cheap"
    budgets: BudgetConfig = Field(default_factory=BudgetConfig)
    seed_owner_email: str | None = None
    features: dict[str, bool] = Field(
        default_factory=lambda: {
            "telegram": False,
            "voice": False,
            "operator_mode": True,
            "vscode_bridge": True,
        }
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    hub_id: str = "dev"
    hub_mode: HubMode = HubMode.DEDICATED
    database_url: str = "postgresql+asyncpg://aihub:aihub@localhost:5432/aihub"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me-in-production-please-use-long-secret"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    refresh_token_days: int = 14
    litellm_base_url: str = "http://localhost:4000"
    litellm_api_key: str = "sk-litellm-local"
    hub_config_path: str | None = None
    cors_origins: str = "http://localhost:3000"

    def load_hub_config(self) -> HubConfig:
        path = Path(self.hub_config_path) if self.hub_config_path else None
        if path and path.exists():
            data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            cfg = HubConfig.model_validate(data)
            return cfg
        return HubConfig(hub_id=self.hub_id, mode=self.hub_mode)


def get_settings() -> Settings:
    return Settings()
