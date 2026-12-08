import threading
from datetime import UTC

from sqlalchemy import Engine

from mltp.core.migrate import upgrade_schema
from mltp.jobs.service import JobService


def test_enqueue_creates_a_queued_job_with_utc_times(service: JobService) -> None:
    job_id = service.enqueue("sleep", {"seconds": 1})

    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "queued"
    assert job["progress"] == 0
    assert job["params"] == {"seconds": 1}
    assert job["created_at"].tzinfo is UTC
    assert job["started_at"] is None


def test_get_unknown_job_is_none(service: JobService) -> None:
    assert service.get(999) is None


def test_claim_takes_oldest_first_and_marks_running(service: JobService) -> None:
    first = service.enqueue("sleep", {})
    second = service.enqueue("sleep", {})

    assert service.claim(limit=5) == first
    assert service.claim(limit=5) == second
    assert service.claim(limit=5) is None
    job = service.get(first)
    assert job is not None
    assert job["status"] == "running"
    assert job["started_at"] is not None


def test_claim_respects_the_concurrency_limit(service: JobService) -> None:
    for _ in range(3):
        service.enqueue("sleep", {})

    assert service.claim(limit=1) is not None
    assert service.claim(limit=1) is None
    assert service.claim(limit=2) is not None
    assert service.claim(limit=2) is None


def test_concurrent_workers_never_receive_the_same_job(service: JobService) -> None:
    total = 40
    for _ in range(total):
        service.enqueue("sleep", {})
    claimed: list[int] = []
    guard = threading.Lock()

    def worker() -> None:
        while (job_id := service.claim(limit=1000)) is not None:
            with guard:
                claimed.append(job_id)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(claimed) == total
    assert len(set(claimed)) == total


def test_progress_is_clamped_and_only_applies_to_running_jobs(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})
    service.set_progress(job_id, 0.5)  # still queued: ignored
    assert service.get(job_id)["progress"] == 0  # type: ignore[index]

    service.claim(limit=1)
    service.set_progress(job_id, 7.0, "step 1")
    job = service.get(job_id)
    assert job is not None
    assert job["progress"] == 1.0
    assert job["stage"] == "step 1"
    service.set_progress(job_id, -3)
    assert service.get(job_id)["progress"] == 0  # type: ignore[index]


def test_every_change_bumps_the_version(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})
    versions = [service.get(job_id)["version"]]  # type: ignore[index]
    service.claim(limit=1)
    versions.append(service.get(job_id)["version"])  # type: ignore[index]
    service.set_progress(job_id, 0.3)
    versions.append(service.get(job_id)["version"])  # type: ignore[index]
    service.finish_ok(job_id, {"ok": True})
    versions.append(service.get(job_id)["version"])  # type: ignore[index]

    assert versions == sorted(set(versions))


def test_log_keeps_only_the_most_recent_characters(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})
    service.claim(limit=1)
    line = "x" * 1000
    for _ in range(100):
        service.append_log(job_id, line)

    log = service.get(job_id)["log"]  # type: ignore[index]
    assert len(log) == 64 * 1024


def test_a_finished_job_is_never_overwritten_by_a_late_update(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})
    service.claim(limit=1)
    service.finish_ok(job_id, {"done": 1})

    service.set_progress(job_id, 0.1)
    service.fail(job_id, "job.failed")
    service.mark_cancelled(job_id)

    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "succeeded"
    assert job["progress"] == 1.0
    assert job["result"] == {"done": 1}
    assert job["error_code"] is None


def test_fail_records_code_and_trims_detail(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})
    service.claim(limit=1)
    service.fail(job_id, "job.failed", "e" * 5000)

    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "failed"
    assert job["error_code"] == "job.failed"
    assert len(job["error_detail"]) == 2000
    assert job["finished_at"] is not None


def test_cancel_a_queued_job_takes_effect_at_once(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})

    assert service.cancel(job_id) == "cancelled"
    assert service.get(job_id)["status"] == "cancelled"  # type: ignore[index]
    assert service.claim(limit=1) is None


def test_cancel_a_running_job_only_requests_it(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})
    service.claim(limit=1)

    assert service.cancel(job_id) == "requested"
    job = service.get(job_id)
    assert job is not None
    assert job["status"] == "running"
    assert job["cancel_requested"] is True
    assert service.is_cancel_requested(job_id)


def test_cancel_outcomes_for_finished_and_missing_jobs(service: JobService) -> None:
    job_id = service.enqueue("sleep", {})
    service.claim(limit=1)
    service.finish_ok(job_id, None)

    assert service.cancel(job_id) == "terminal"
    assert service.cancel(12345) == "missing"


def test_recover_stale_fails_only_running_jobs(service: JobService) -> None:
    running = service.enqueue("sleep", {})
    waiting = service.enqueue("sleep", {})
    service.claim(limit=1)

    assert service.recover_stale() == 1

    job = service.get(running)
    assert job is not None
    assert job["status"] == "failed"
    assert job["error_code"] == "job.worker_restarted"
    assert service.get(waiting)["status"] == "queued"  # type: ignore[index]
    assert service.recover_stale() == 0


def test_list_filters_by_status_and_pages_newest_first(service: JobService) -> None:
    ids = [service.enqueue("sleep", {}) for _ in range(5)]
    service.claim(limit=1)

    queued, queued_total = service.list_jobs(["queued"])
    assert queued_total == 4
    assert [j["id"] for j in queued] == sorted(ids[1:], reverse=True)

    page, total = service.list_jobs(limit=2, offset=1)
    assert total == 5
    assert [j["id"] for j in page] == [ids[3], ids[2]]


def test_summary_counts_every_status(service: JobService) -> None:
    a = service.enqueue("sleep", {})
    service.enqueue("sleep", {})
    service.claim(limit=1)
    service.finish_ok(a, None)

    summary = service.summary()

    assert summary == {"queued": 1, "running": 0, "succeeded": 1, "failed": 0, "cancelled": 0}


def test_upgrading_twice_is_safe(engine: Engine, service: JobService) -> None:
    job_id = service.enqueue("sleep", {})

    upgrade_schema(engine)

    assert service.get(job_id) is not None
