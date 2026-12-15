"""Start the training process, follow it, and stop it when asked."""

import contextlib
import json
import os
import queue
import subprocess  # noqa: S404 - starts this project's own module with fixed arguments
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from mltp.training.errors import TrainError
from mltp.training.spec import ERROR_FILE, RESULT_FILE

POLL_SECONDS = 0.2
LOG_TAIL = 30
TABULAR_CHILD = "mltp.training.child"


class RunSpec(Protocol):
    """What the runner needs of a spec: where to work and how to write it as JSON."""

    @property
    def out_dir(self) -> str: ...

    def model_dump_json(self) -> str: ...


class RunCancelled(Exception):  # noqa: N818 - a state, not an error
    """The run was stopped on request."""


def kill_tree(process: subprocess.Popen[str]) -> None:
    """Stop the training process and anything it started."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(  # noqa: S603 - fixed program and a number we own
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],  # noqa: S607
            capture_output=True,
            check=False,
        )
    else:
        import signal

        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)  # type: ignore[attr-defined,unused-ignore]
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def _pump(stream: Any, lines: queue.Queue[str]) -> None:
    for line in stream:
        lines.put(line.rstrip("\n"))
    lines.put("")  # marks the end of the output


def run_in_process(
    spec: RunSpec,
    should_stop: Callable[[], bool],
    on_progress: Callable[[float, str], None],
    on_log: Callable[[str], None],
    module: str = TABULAR_CHILD,
) -> dict[str, Any]:
    """Run ``spec`` in a new process (``python -m <module> spec.json``) and return its result.

    Raises ``RunCancelled`` if ``should_stop`` turned true (the process is killed and the files
    of the run removed), and ``TrainError`` if the run failed or the process died.
    """
    out = Path(spec.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for stale in (RESULT_FILE, ERROR_FILE):
        (out / stale).unlink(missing_ok=True)
    spec_file = out / "spec.json"
    spec_file.write_text(spec.model_dump_json(), encoding="utf-8")

    process = subprocess.Popen(  # noqa: S603 - this interpreter and our own module
        [sys.executable, "-m", module, str(spec_file)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=os.name != "nt",
    )
    assert process.stdout is not None  # noqa: S101 - piped above
    lines: queue.Queue[str] = queue.Queue()
    threading.Thread(target=_pump, args=(process.stdout, lines), daemon=True).start()

    tail: list[str] = []
    finished_output = False
    try:
        while not (finished_output and process.poll() is not None):
            if should_stop():
                kill_tree(process)
                raise RunCancelled
            try:
                line = lines.get(timeout=POLL_SECONDS)
            except queue.Empty:
                continue
            if line == "":
                finished_output = True
                continue
            try:
                message = json.loads(line)
                on_progress(float(message["fraction"]), str(message["stage"]))
                if message.get("log"):
                    on_log(str(message["log"]))
            except (ValueError, KeyError, TypeError):
                # anything else the process printed (a library warning) is kept for the log
                tail = [*tail, line][-LOG_TAIL:]
        code = process.wait()
    except BaseException:
        kill_tree(process)
        raise

    error_file = out / ERROR_FILE
    if error_file.is_file():
        failure = json.loads(error_file.read_text(encoding="utf-8"))
        raise TrainError(failure["code"], failure.get("params"), failure.get("detail", ""))
    result_file = out / RESULT_FILE
    if code != 0 or not result_file.is_file():
        raise TrainError("training.crashed", {"exit_code": code}, "\n".join(tail)[-2000:])
    return json.loads(result_file.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
