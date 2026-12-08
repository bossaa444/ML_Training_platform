import threading
import time
from typing import Any

import pytest

from mltp.jobs.context import JobContext, JobFailure
from mltp.jobs.registry import REGISTRY, JobType, SleepParams
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker


def make_worker(service: JobService, concurrent: int = 1) -> Worker:
    return Worker(service, max_concurrent=concurrent, poll_seconds=0.02)


def wait_for(predicate: Any, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("condition not met in time")


def test_run_once_returns_false_when_the_queue_is_empty(service: JobService) -> None:
    assert make_worker(service).run_once() is False


def test_a_sleep_job_runs_to_success(service: JobService) -> None:
    job_id = service.enqueue("sleep", {"seconds": 0.05, "steps": 5})

    assert make_worker(service).run_once() is True

    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "succeeded"
    assert job["progress"] == 1.0
    assert job["result"] == {"steps": 5}
    assert "step 5 done" in job["log"]
    assert job["finished_at"] is not None


def test_a_handler_can_fail_with_a_translatable_code(service: JobService) -> None:
    job_id = service.enqueue("sleep", {"seconds": 0.05, "steps": 5, "fail_at_step": 3})

    make_worker(service).run_once()

    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "failed"
    assert job["error_code"] == "job.sample_failure"
    assert 0 < job["progress"] < 1  # it got part way, then stopped


def test_an_unknown_job_type_fails_instead_of_stalling(service: JobService) -> None:
    job_id = service.enqueue("no_such_type", {})

    make_worker(service).run_once()

    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "failed"
    assert job["error_code"] == "job.unknown_type"


def test_invalid_stored_params_fail_the_job(service: JobService) -> None:
    job_id = service.enqueue("sleep", {"seconds": -5})

    make_worker(service).run_once()

    assert service.get(job_id)["status"] == "failed"  # type: ignore[index]


def test_a_crashing_handler_fails_its_job_and_not_the_worker(
    service: JobService, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(_ctx: JobContext, _params: SleepParams) -> dict[str, Any]:
        raise RuntimeError("disk on fire")

    monkeypatch.setitem(REGISTRY, "boom", JobType("boom", SleepParams, boom))
    crashed = service.enqueue("boom", {})
    after = service.enqueue("sleep", {"seconds": 0, "steps": 1})
    worker = make_worker(service)

    worker.run_once()
    worker.run_once()

    job = service.get(crashed)
    assert job is not None
    assert job["status"] == "failed"
    assert job["error_code"] == "job.failed"
    assert "disk on fire" in job["error_detail"]
    assert service.get(after)["status"] == "succeeded"  # type: ignore[index]


def test_a_running_job_stops_when_cancelled(service: JobService) -> None:
    job_id = service.enqueue("sleep", {"seconds": 30, "steps": 30})
    thread = threading.Thread(target=make_worker(service).run_once)
    thread.start()
    wait_for(lambda: service.get(job_id)["status"] == "running")  # type: ignore[index]

    assert service.cancel(job_id) == "requested"
    thread.join(timeout=5)

    assert not thread.is_alive()
    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "cancelled"
    assert job["progress"] < 1


def test_run_forever_processes_the_queue_and_stops_cleanly(service: JobService) -> None:
    ids = [service.enqueue("sleep", {"seconds": 0.02, "steps": 2}) for _ in range(3)]
    stop = threading.Event()
    thread = threading.Thread(target=make_worker(service).run_forever, args=(stop,))
    thread.start()

    wait_for(lambda: all(service.get(i)["status"] == "succeeded" for i in ids))  # type: ignore[index]
    stop.set()
    thread.join(timeout=5)

    assert not thread.is_alive()


def test_starting_a_worker_fails_jobs_a_dead_worker_left_running(service: JobService) -> None:
    orphan = service.enqueue("sleep", {})
    service.claim(limit=1)  # "running", but nobody is working on it
    stop = threading.Event()
    stop.set()  # start and stop at once; recovery runs before the loop

    make_worker(service).run_forever(stop)

    job = service.get(orphan)
    assert job is not None
    assert job["status"] == "failed"
    assert job["error_code"] == "job.worker_restarted"


def test_the_concurrency_limit_holds_while_running(service: JobService) -> None:
    ids = [service.enqueue("sleep", {"seconds": 0.4, "steps": 4}) for _ in range(4)]
    stop = threading.Event()
    thread = threading.Thread(target=make_worker(service, concurrent=2).run_forever, args=(stop,))
    thread.start()

    peak = 0
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        peak = max(peak, service.summary()["running"])
        if all(service.get(i)["status"] == "succeeded" for i in ids):  # type: ignore[index]
            break
        time.sleep(0.02)
    stop.set()
    thread.join(timeout=5)

    assert peak == 2


def test_job_failure_carries_code_and_detail() -> None:
    failure = JobFailure("job.x", "why")
    assert (failure.code, failure.detail) == ("job.x", "why")
