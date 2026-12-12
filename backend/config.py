"""Application configuration and dynamic environment settings."""

from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class LLMConfig(BaseModel):
    provider: str = "none"
    api_key: str = ""
    model: str = "llama-3.3-70b-versatile"
    base_url: str = ""
    timeout_seconds: float = 15.0

    @property
    def is_configured(self) -> bool:
        return self.provider not in {"", "none"} and bool(self.api_key)


def get_llm_config() -> LLMConfig:
    """Read live LLM settings from environment variables so runtime/test overrides take effect."""
    provider = os.getenv("LLM_PROVIDER", "none").strip().lower()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    default_model = (
        "llama-3.3-70b-versatile"
        if provider == "groq"
        else ("gemini-2.0-flash" if provider == "gemini" else "gpt-4o-mini")
    )
    model = os.getenv("LLM_MODEL", default_model).strip() or default_model
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "15.0"))
    return LLMConfig(
        provider=provider,
        api_key=api_key,
        model=model,
        base_url=base_url,
        timeout_seconds=timeout,
    )


class Settings(BaseModel):
    app_name: str = os.getenv("APP_NAME", "Employee Learning Path Advisory Agent")
    environment: str = os.getenv("ENVIRONMENT", "development")
    data_dir: Path = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
    sqlite_db_path: Path = Path(
        os.getenv("SQLITE_DB_PATH", str(BASE_DIR / "data" / "advisory_sessions.db"))
    ).resolve()

    # Configurable LLM provider (never exposed to frontend)
    llm_provider: str = os.getenv("LLM_PROVIDER", "none").strip().lower()
    llm_api_key: str = os.getenv("LLM_API_KEY", "").strip()
    llm_model: str = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile").strip()
    llm_base_url: str = os.getenv("LLM_BASE_URL", "").strip()

    # Fallback policy bounds (actual values are extracted from learning_policy.pdf)
    default_annual_budget_cap: float = float(os.getenv("POLICY_ANNUAL_BUDGET_CAP", "600"))
    default_min_weekly_hours: float = float(os.getenv("POLICY_MIN_WEEKLY_HOURS", "2"))
    default_max_weekly_hours: float = float(os.getenv("POLICY_MAX_WEEKLY_HOURS", "8"))
    default_max_duration_weeks: int = int(os.getenv("POLICY_MAX_DURATION_WEEKS", "26"))


settings = Settings()
