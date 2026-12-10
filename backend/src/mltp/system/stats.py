"""A snapshot of the machine: processor, memory, graphics card, disk, and what this tool keeps."""

import shutil
import subprocess  # noqa: S404 - runs one fixed, known program
from pathlib import Path
from typing import Any

import psutil

from mltp.settings import Settings
from mltp.training.gpu import QUERY, parse_smi

LIVE_QUERY = f"{QUERY},memory.used,utilization.gpu"


def gpu_usage() -> list[dict[str, Any]]:
    """Each graphics card with how much of it is in use now. Empty if there is none."""
    program = shutil.which("nvidia-smi")
    if program is None:
        return []
    try:
        done = subprocess.run(  # noqa: S603 - fixed arguments, no user input
            [program, f"--query-gpu={LIVE_QUERY}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    cards = []
    for line, base in zip(done.stdout.splitlines(), parse_smi(done.stdout), strict=False):
        parts = [p.strip() for p in line.split(",")]
        try:
            used, load = int(float(parts[3])), int(float(parts[4]))
        except (IndexError, ValueError):  # a card that reports nothing about its use
            cards.append({**base, "memory_used_mb": None, "utilization_percent": None})
            continue
        cards.append({**base, "memory_used_mb": used, "utilization_percent": load})
    return cards


def folder_bytes(path: Path, limit_files: int = 200_000) -> int:
    """Total size of the files under ``path``. Stops counting at a very large tree."""
    total = 0
    seen = 0
    for item in path.rglob("*"):
        seen += 1
        if seen > limit_files:
            break
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def collect(settings: Settings) -> dict[str, Any]:
    memory = psutil.virtual_memory()
    data = settings.data_dir
    data.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(data)
    kept = {
        "datasets": settings.datasets_dir,
        "uploads": settings.uploads_dir,
        "runs": settings.runs_dir,
        "predictions": settings.predictions_dir,
        "tmp": settings.tmp_dir,
    }
    return {
        "cpu": {
            "percent": psutil.cpu_percent(interval=0.2),
            "cores": psutil.cpu_count(logical=True) or 1,
        },
        "memory": {
            "total_bytes": memory.total,
            "used_bytes": memory.total - memory.available,
            "percent": memory.percent,
        },
        "disk": {
            "total_bytes": disk.total,
            "used_bytes": disk.used,
            "free_bytes": disk.free,
            "kept_bytes": {
                name: folder_bytes(path) if path.is_dir() else 0 for name, path in kept.items()
            },
            "database_bytes": settings.db_path.stat().st_size if settings.db_path.exists() else 0,
        },
        "gpus": gpu_usage(),
    }
