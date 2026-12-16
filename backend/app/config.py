"""Application settings for IncidentBrain (v3 Reconciled Contract)."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed configuration for FastAPI, Groq, Hindsight, and Postgres."""

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM & Free-Tier Cascade
    groq_api_key: str = ""
    gemini_api_key: str = ""
    groq_primary_model: str = "openai/gpt-oss-120b"
    groq_secondary_model: str = "qwen/qwen3-32b"
    groq_fast_fallback_model: str = "llama-3.3-70b-versatile"
    groq_instant_model: str = "llama-3.1-8b-instant"
    gemini_fallback_model: str = "gemini-2.5-flash"

    # Hindsight Memory Engine
    hindsight_mode: str = "local"  # "local" | "cloud"
    hindsight_base_url: str = "http://localhost:8888"
    hindsight_cloud_url: str = "https://api.hindsight.vectorize.io"
    hindsight_api_key: str = ""

    # Postgres
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/incidentbrain"

    # Tenant & Bank Defaults
    default_org_id: str = "acme-fintech"
    default_bank_id: str = "org:acme-fintech:platform:core"

    # Band AI Desktop Mesh
    band_ai_url: str = "http://localhost:7777"
    band_ai_fallback_simulator: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
