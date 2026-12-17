"""Application settings for IncidentBrain (v3 Reconciled Contract)."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Environment-backed configuration for FastAPI, Groq, Hindsight, and Postgres."""

    model_config = SettingsConfigDict(
        env_file=(_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM & Free-Tier Cascade
    groq_api_key: str = ""
    gemini_api_key: str = ""
    gemini_api_key_2: str = ""
    groq_primary_model: str = "openai/gpt-oss-120b"
    groq_secondary_model: str = "qwen/qwen3.8-27b"
    groq_fast_fallback_model: str = "openai/gpt-oss-20b"
    groq_instant_model: str = "openai/gpt-oss-20b"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"

    @property
    def gemini_api_keys(self) -> list[str]:
        """Return deduplicated, configured Gemini API keys in priority order."""
        return list(
            dict.fromkeys(
                key.strip()
                for key in (self.gemini_api_key, self.gemini_api_key_2)
                if key and key.strip()
            )
        )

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
    band_cli_path: str = r"D:\CLG Software\Band\band.exe"
    band_war_room_id: str = ""
    band_agent_owner: str = "prajapatinikhil598"
    band_desktop_timeout_seconds: int = 8
    band_max_agent_turns: int = 4
    band_cli_live_dispatch: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
