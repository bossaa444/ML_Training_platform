"""Application settings, read from environment variables prefixed with ``MLTP_``."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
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
    log_format: Literal["text", "json"] = Field(
        default="text", description="`json` writes one JSON object per line, for log collectors."
    )

    max_concurrent_jobs: int = Field(default=1, ge=1, le=32, description="Jobs running at once.")
    worker_poll_seconds: float = Field(default=1.0, gt=0, description="Idle wait between polls.")
    sse_poll_seconds: float = Field(default=0.5, gt=0, description="How often a stream re-reads.")

    max_upload_bytes: int = Field(default=20 * 1024**3, gt=0, description="Largest accepted file.")
    duckdb_memory_limit: str = Field(
        default="2GB", description="RAM DuckDB may use; beyond it, work spills to data/tmp."
    )
    duckdb_threads: int | None = Field(default=None, ge=1, description="Default: all cores.")

    train_memory_budget_mb: int = Field(
        default=2048, ge=64, description="RAM a training run plans for; bigger tables are sampled."
    )
    train_threads: int | None = Field(default=None, ge=1, description="Default: all cores.")
    gpu: Literal["auto", "off"] = Field(
        default="auto", description="`auto` uses an NVIDIA GPU when found; `off` never does."
    )
    secret_key: SecretStr | None = Field(
        default=None,
        description="Fernet key that protects connector passwords and tokens. If unset, one is "
        "created in data/secret.key on first use.",
    )
    files_dirs: list[Path] | None = Field(
        default=None,
        description="Folders on this server that file connectors may read. Default: data/files.",
    )
    connector_chunk_rows: int = Field(
        default=50_000, ge=100, description="Rows a connector holds in RAM while it fetches."
    )
    connector_timeout_seconds: float = Field(default=30.0, gt=0, description="Per request.")
    auth_enabled: bool = Field(
        default=True,
        description="Require a login for the API. Turn off only if nobody else can reach it.",
    )
    session_hours: int = Field(default=12, ge=1, le=24 * 30, description="How long a login lasts.")
    cookie_secure: Literal["auto", "always", "never"] = Field(
        default="auto", description="`auto` marks the cookie Secure when the request used HTTPS."
    )
    login_max_failures: int = Field(default=5, ge=1, le=100, description="Wrong passwords allowed.")
    login_window_minutes: int = Field(default=15, ge=1, le=1440, description="…within this time.")
    predict_chunk_rows: int = Field(
        default=50_000, ge=100, description="Rows a batch prediction holds in RAM at once."
    )
    predict_json_max_rows: int = Field(
        default=1000, ge=1, description="Most rows `POST /api/models/{id}/predict` accepts."
    )
    image_max_archive_bytes: int = Field(
        default=4 * 1024**3, gt=0, description="Largest accepted image zip."
    )
    image_max_uncompressed_bytes: int = Field(
        default=20 * 1024**3, gt=0, description="Most a zip may expand to, counted while reading."
    )
    image_max_files: int = Field(
        default=200_000, ge=1, description="Most entries one image import may hold."
    )
    image_max_pixels: int = Field(
        default=50_000_000, ge=1, description="Most pixels one image may have."
    )
    predict_image_max_bytes: int = Field(
        default=10 * 1024**2, gt=0, description="Largest single image sent for prediction."
    )
    predict_image_chunk_rows: int = Field(
        default=256, ge=1, description="Images a batch image prediction holds in RAM at once."
    )
    image_workers: int = Field(
        default=2, ge=0, le=32, description="Processes that load images while training; 0 = one."
    )
    config_dir: Path = Field(default=REPO_ROOT / "config", description="Holds models.yaml.")
    pretrained_dir: Path = Field(
        default=REPO_ROOT / "pretrained",
        description="Pretrained weights, filled by scripts/download_pretrained.py.",
    )

    @property
    def models_config(self) -> Path:
        return self.config_dir / "models.yaml"

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def files_roots(self) -> list[Path]:
        """The folders file connectors may read, as absolute paths."""
        return [p.resolve() for p in (self.files_dirs or [self.data_dir / "files"])]

    @property
    def predictions_dir(self) -> Path:
        return self.data_dir / "predictions"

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
