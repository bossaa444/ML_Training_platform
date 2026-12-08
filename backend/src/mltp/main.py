"""FastAPI application factory."""

import logging

from fastapi import FastAPI

from mltp import __version__
from mltp.core.spa import mount_spa
from mltp.settings import Settings, get_settings
from mltp.system.router import router as system_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)

    app = FastAPI(title="ML Training Platform", version=__version__)
    app.include_router(system_router)

    # Registered last so the catch-all never shadows an API route.
    if settings.frontend_dir.is_dir():
        mount_spa(app, settings.frontend_dir)
    return app


app = create_app()
