"""Application settings, read from environment variables prefixed with ``MLTP_``."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MLTP_", env_file=".env", extra="ignore")

    data_dir: Path = Field(default=REPO_ROOT / "data", description="Runtime data (gitignored).")
    frontend_dir: Path = Field(
        default=REPO_ROOT / "frontend" / "build",
        description="Built SvelteKit app. Served only if the directory exists.",
    )
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
