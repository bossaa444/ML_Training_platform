"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mltp import __version__
from mltp.access.projects import ProjectService
from mltp.access.router import router as projects_router
from mltp.auth.middleware import AuthMiddleware
from mltp.auth.router import router as auth_router
from mltp.auth.service import AuthService
from mltp.connectors.crypto import load_box
from mltp.connectors.router import router as connectors_router
from mltp.connectors.service import ConnectorService
from mltp.core.db import make_engine
from mltp.core.errors import install_error_handlers
from mltp.core.logs import configure_logging
from mltp.core.migrate import upgrade_schema
from mltp.core.spa import mount_spa
from mltp.datasets.router import router as datasets_router
from mltp.datasets.service import DatasetService
from mltp.housekeeping.router import router as housekeeping_router
from mltp.jobs.router import router as jobs_router
from mltp.jobs.service import JobService
from mltp.serving.predict import ModelCache
from mltp.serving.router import router as serving_router
from mltp.settings import Settings, get_settings
from mltp.system.router import router as system_router
from mltp.training.router import router as training_router
from mltp.training.service import TrainingService
from mltp.vision.router import router as images_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Opened at startup rather than at import, so importing the module has no side effects.
        for directory in (
            settings.uploads_dir,
            settings.datasets_dir,
            settings.tmp_dir,
            settings.runs_dir,
            settings.predictions_dir,
            *([settings.data_dir / "files"] if settings.files_dirs is None else []),
        ):
            directory.mkdir(parents=True, exist_ok=True)
        engine = make_engine(settings.db_path)
        upgrade_schema(engine)
        app.state.engine = engine
        app.state.job_service = JobService(engine)
        app.state.dataset_service = DatasetService(engine)
        app.state.training_service = TrainingService(engine)
        app.state.project_service = ProjectService(engine)
        app.state.model_cache = ModelCache()
        app.state.connector_service = ConnectorService(engine, load_box(settings))
        app.state.auth_service = AuthService(
            engine,
            session_hours=settings.session_hours,
            max_failures=settings.login_max_failures,
            window_minutes=settings.login_window_minutes,
        )
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="ML Training Platform", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    install_error_handlers(app)
    if settings.auth_enabled:
        app.add_middleware(AuthMiddleware)
    app.include_router(system_router)
    app.include_router(auth_router)
    app.include_router(projects_router)
    app.include_router(jobs_router)
    app.include_router(datasets_router)
    app.include_router(images_router)
    app.include_router(training_router)
    app.include_router(serving_router)
    app.include_router(connectors_router)
    app.include_router(housekeeping_router)

    # Registered last so the catch-all never shadows an API route.
    if settings.frontend_dir.is_dir():
        mount_spa(app, settings.frontend_dir)
    return app


app = create_app()
