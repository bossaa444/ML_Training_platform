"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mltp import __version__
from mltp.core.db import make_engine
from mltp.core.errors import install_error_handlers
from mltp.core.migrate import upgrade_schema
from mltp.core.spa import mount_spa
from mltp.datasets.router import router as datasets_router
from mltp.datasets.service import DatasetService
from mltp.jobs.router import router as jobs_router
from mltp.jobs.service import JobService
from mltp.settings import Settings, get_settings
from mltp.system.router import router as system_router
from mltp.training.router import router as training_router
from mltp.training.service import TrainingService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Opened at startup rather than at import, so importing the module has no side effects.
        for directory in (
            settings.uploads_dir,
            settings.datasets_dir,
            settings.tmp_dir,
            settings.runs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        engine = make_engine(settings.db_path)
        upgrade_schema(engine)
        app.state.engine = engine
        app.state.job_service = JobService(engine)
        app.state.dataset_service = DatasetService(engine)
        app.state.training_service = TrainingService(engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="ML Training Platform", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    install_error_handlers(app)
    app.include_router(system_router)
    app.include_router(jobs_router)
    app.include_router(datasets_router)
    app.include_router(training_router)

    # Registered last so the catch-all never shadows an API route.
    if settings.frontend_dir.is_dir():
        mount_spa(app, settings.frontend_dir)
    return app


app = create_app()
