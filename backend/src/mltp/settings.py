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

    max_concurrent_jobs: int = Field(default=1, ge=1, le=32, description="Jobs running at once.")
    worker_poll_seconds: float = Field(default=1.0, gt=0, description="Idle wait between polls.")
    sse_poll_seconds: float = Field(default=0.5, gt=0, description="How often a stream re-reads.")

    max_upload_bytes: int = Field(default=20 * 1024**3, gt=0, description="Largest accepted file.")
    duckdb_memory_limit: str = Field(
        default="2GB", description="RAM DuckDB may use; beyond it, work spills to data/tmp."
    )
    duckdb_threads: int | None = Field(default=None, ge=1, description="Default: all cores.")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "metadata.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def datasets_dir(self) -> Path:
        return self.data_dir / "datasets"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"


@lru_cache
def get_settings() -> Settings:
    return Settings()
