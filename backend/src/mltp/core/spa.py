"""Serve the built SvelteKit single-page app from FastAPI."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse


def mount_spa(app: FastAPI, root: Path) -> None:
    """Serve files from ``root``; any unknown non-API path returns ``index.html``.

    Client-side routing (``/datasets``, ``/jobs`` ...) needs the fallback so a page
    refresh does not return 404. Paths are resolved and checked against ``root`` so
    ``..`` segments cannot escape the build directory.
    """
    base = root.resolve()
    index = base / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        candidate = (base / path).resolve()
        if candidate.is_file() and candidate.is_relative_to(base):
            return FileResponse(candidate)
        return FileResponse(index)
