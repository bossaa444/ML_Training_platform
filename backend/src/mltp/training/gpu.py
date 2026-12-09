"""Is there a GPU to train on? Asked of the NVIDIA driver, with no deep learning library needed."""

import shutil
import subprocess  # noqa: S404 - runs one fixed, known program
from functools import lru_cache
from typing import Any

QUERY = "name,memory.total,driver_version"


def parse_smi(output: str) -> list[dict[str, Any]]:
    """GPUs from ``nvidia-smi --format=csv,noheader,nounits`` text. Bad lines are skipped."""
    gpus = []
    for line in output.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3 or not parts[0]:
            continue
        try:
            memory_mb = int(float(parts[1]))
        except ValueError:
            continue
        gpus.append({"name": parts[0], "memory_mb": memory_mb, "driver": parts[2]})
    return gpus


@lru_cache(maxsize=1)
def detect_gpus() -> tuple[dict[str, Any], ...]:
    """The GPUs the driver reports; empty when there is no driver, no GPU or it does not answer."""
    program = shutil.which("nvidia-smi")
    if program is None:
        return ()
    try:
        done = subprocess.run(  # noqa: S603 - fixed arguments, no user input
            [program, f"--query-gpu={QUERY}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ()
    return tuple(parse_smi(done.stdout)) if done.returncode == 0 else ()


def choose_device(want_gpu: bool, model_supports_gpu: bool, mode: str) -> str:
    """``"cuda"`` if the run should use the GPU, else ``"cpu"``.

    ``mode`` is the server setting: ``off`` never uses a GPU, ``auto`` uses one when found.
    """
    if mode == "off" or not want_gpu or not model_supports_gpu:
        return "cpu"
    return "cuda" if detect_gpus() else "cpu"
