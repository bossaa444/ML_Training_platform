"""The worker process: ``python -m mltp.jobs.worker`` (or the ``mltp-worker`` command)."""

import logging
import signal
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from types import FrameType

from mltp.core.db import make_engine
from mltp.core.logs import configure_logging
from mltp.core.migrate import upgrade_schema
from mltp.jobs.runner import run_job
from mltp.jobs.service import JobService
from mltp.settings import Settings, get_settings
from mltp.vision.recovery import clean_stale_image_work

log = logging.getLogger(__name__)


class Worker:
    def __init__(
        self,
        service: JobService,
        max_concurrent: int,
        poll_seconds: float,
        settings: Settings | None = None,
    ) -> None:
        self.service = service
        self.max_concurrent = max_concurrent
        self.poll_seconds = poll_seconds
        self.settings = settings

    def run_once(self) -> bool:
        """Claim and run one job on this thread. Returns False when nothing was waiting."""
        job_id = self.service.claim(self.max_concurrent)
        if job_id is None:
            return False
        run_job(self.service, job_id, self.settings)
        return True

    def recover(self) -> int:
        """What a worker does on start: fail jobs a dead worker left running, then clean up
        the image versions and runs they leave behind. Returns the number of jobs failed."""
        recovered = self.service.recover_stale()
        if recovered:
            log.warning("marked %s job(s) left running by a previous worker as failed", recovered)
        if self.settings is not None:
            cleaned = clean_stale_image_work(self.service.engine, self.settings)
            if cleaned:
                log.warning("cleaned up %s image version(s) or run(s) left half done", cleaned)
        return recovered

    def run_forever(self, stop: threading.Event) -> None:
        self.recover()

        in_flight: set[Future[None]] = set()
        with ThreadPoolExecutor(max_workers=self.max_concurrent) as pool:
            while not stop.is_set():
                in_flight = {f for f in in_flight if not f.done()}
                job_id = (
                    self.service.claim(self.max_concurrent)
                    if len(in_flight) < self.max_concurrent
                    else None
                )
                if job_id is not None:
                    in_flight.add(pool.submit(run_job, self.service, job_id, self.settings))
                    continue
                stop.wait(self.poll_seconds)
            # Leaving the with-block waits for running jobs; a hard kill is handled by recovery.


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    for directory in (settings.uploads_dir, settings.datasets_dir, settings.tmp_dir):
        directory.mkdir(parents=True, exist_ok=True)
    engine = make_engine(settings.db_path)
    upgrade_schema(engine)
    worker = Worker(
        JobService(engine), settings.max_concurrent_jobs, settings.worker_poll_seconds, settings
    )

    stop = threading.Event()

    def _stop(_signum: int, _frame: FrameType | None) -> None:
        log.info("stop requested; finishing running jobs")
        stop.set()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    log.info("worker started (max %s concurrent)", settings.max_concurrent_jobs)
    worker.run_forever(stop)
    engine.dispose()


if __name__ == "__main__":
    main()
