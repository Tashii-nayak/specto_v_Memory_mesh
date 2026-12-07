"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
BACKEND_ENV = Path(__file__).resolve().parents[2] / ".env"

PLACEHOLDER_GEMINI_KEYS = {
    "your_gemini_api_key_here",
    "your-gemini-api-key",
    "your_api_key_here",
    "replace_with_your_gemini_api_key",
    "changeme",
    "placeholder",
    "none",
    "null",
}


def is_valid_gemini_api_key(api_key: Optional[str]) -> bool:
    """Return True only when a non-empty, non-placeholder Gemini API key is set."""
    key = (api_key or "").strip()
    if not key:
        return False
    lowered = key.lower()
    if lowered in PLACEHOLDER_GEMINI_KEYS:
        return False
    if lowered.startswith("<") and lowered.endswith(">"):
        return False
    return True


class Settings(BaseSettings):
    """Runtime settings for MemoryMesh backend."""

    model_config = SettingsConfigDict(
        env_file=[str(ROOT_ENV), str(BACKEND_ENV)],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MemoryMesh"
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    mongodb_uri: str = Field(default="mongodb://localhost:27017")
    mongodb_db_name: str = Field(default="memorymesh")

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")
    gemini_timeout_seconds: float = Field(default=30.0, gt=0.0)

    embedding_model: str = Field(default="all-MiniLM-L6-v2")
    faiss_index_dir: str = Field(default="./data/faiss_index")

    @property
    def cors_origin_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_gemini_configured(self) -> bool:
        """Check whether a non-placeholder Gemini API key is configured."""
        return is_valid_gemini_api_key(self.gemini_api_key)


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
