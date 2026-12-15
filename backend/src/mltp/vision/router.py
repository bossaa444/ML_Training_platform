"""Importing an image dataset: a zip upload, or a folder on the server."""

import io
import shutil
import uuid
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, Response
from PIL import Image
from pydantic import BaseModel, Field

from mltp.access.guard import Guarded
from mltp.access.policy import Action
from mltp.access.principal import CurrentPrincipal
from mltp.auth.deps import CurrentUser
from mltp.connectors.errors import ConnectorError
from mltp.connectors.files import list_folders, resolve_folder
from mltp.core.errors import ApiError
from mltp.datasets.router import Config, Datasets, Jobs
from mltp.datasets.schemas import UploadOut
from mltp.datasets.upload import UploadError, clean_filename, dataset_name, save_stream

router = APIRouter(tags=["images"])


class ImportFolderIn(BaseModel):
    project_id: int
    name: str = Field(min_length=1, max_length=255)
    root: int = Field(ge=0)
    path: str = Field(max_length=1024)


class FolderOut(BaseModel):
    root: int
    path: str


@router.post("/api/datasets/upload-images", response_model=UploadOut, status_code=202)
async def upload_images(
    request: Request,
    datasets: Datasets,
    jobs: Jobs,
    settings: Config,
    who: CurrentUser,
    guard: Guarded,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
    project_id: Annotated[int | None, Query()] = None,
    name: Annotated[str | None, Query(max_length=255)] = None,
) -> UploadOut:
    """Receive a zip of images as the raw request body and queue its import."""
    if project_id is None:
        raise ApiError(422, "project.required")
    guard.project(project_id, Action.EDIT)
    shown = clean_filename(filename)
    if not shown or not shown.lower().endswith(".zip"):
        raise ApiError(415, "dataset.unsupported_type", {"allowed": [".zip"]})

    limit = settings.image_max_archive_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit():
        size = int(declared)
        if size > limit:
            raise ApiError(413, "image.archive_too_large", {"limit_bytes": limit})
        # The archive and the copied images both live on disk for a while.
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(settings.data_dir).free
        if size * 2 > free:
            raise ApiError(
                507, "dataset.insufficient_disk", {"needed_bytes": size * 2, "free_bytes": free}
            )

    raw = settings.uploads_dir / f"{uuid.uuid4().hex}.zip"
    try:
        received = await save_stream(request.stream(), raw, limit, expect_text=False)
    except UploadError as error:
        if error.code == "dataset.too_large":
            raise ApiError(413, "image.archive_too_large", error.params) from error
        raise ApiError(error.status_code, error.code, error.params) from error

    dataset_id, version_id = datasets.create_upload(
        name=(name or "").strip() or dataset_name(shown),
        original_filename=shown,
        source_bytes=received,
        raw_path=str(raw),
        encoding_choice="auto",
        project_id=project_id,
        created_by=who,
        kind="image",
    )
    try:
        job_id = jobs.enqueue(
            "ingest_images",
            {"version_id": version_id, "source": {"kind": "zip", "path": str(raw)}},
            created_by=who,
            project_id=project_id,
        )
    except Exception:
        datasets.mark_failed(version_id, "dataset.ingest_failed", "could not queue the import")
        raw.unlink(missing_ok=True)
        raise
    datasets.attach_job(version_id, job_id)
    return UploadOut(dataset_id=dataset_id, version_id=version_id, job_id=job_id)


@router.post("/api/datasets/import-images", response_model=UploadOut, status_code=202)
def import_images(
    body: ImportFolderIn,
    datasets: Datasets,
    jobs: Jobs,
    settings: Config,
    who: CurrentUser,
    guard: Guarded,
) -> UploadOut:
    """Import the images in a folder on the server (inside the folders the admin allows)."""
    guard.project(body.project_id, Action.EDIT)
    try:
        resolve_folder(settings.files_roots, body.root, body.path)
    except ConnectorError as error:
        raise ApiError(422, error.code, error.params) from error

    dataset_id, version_id = datasets.create_upload(
        name=body.name.strip() or "images",
        original_filename=body.path,
        source_bytes=0,
        raw_path="",
        encoding_choice="auto",
        project_id=body.project_id,
        created_by=who,
        kind="image",
    )
    try:
        job_id = jobs.enqueue(
            "ingest_images",
            {
                "version_id": version_id,
                "source": {"kind": "folder", "root": body.root, "path": body.path},
            },
            created_by=who,
            project_id=body.project_id,
        )
    except Exception:
        datasets.mark_failed(version_id, "dataset.ingest_failed", "could not queue the import")
        raise
    datasets.attach_job(version_id, job_id)
    return UploadOut(dataset_id=dataset_id, version_id=version_id, job_id=job_id)


THUMB_SIDE = 256
THUMB_QUALITY = 80
MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".bmp": "image/bmp",
    ".webp": "image/webp",
}


def _image_file(images_dir: Path, relative: str) -> Path | None:
    """The file ``relative`` names inside ``images_dir``, or ``None`` if it is not a plain
    relative posix path to a regular file there."""
    if not relative or "\x00" in relative or "\\" in relative or ":" in relative:
        return None
    if relative.startswith("/") or ".." in relative.split("/"):
        return None
    root = images_dir.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        return None
    return target


def _thumbnail(source: Path) -> bytes:
    with Image.open(source) as opened:
        opened.load()
        if opened.mode in ("RGBA", "LA", "PA") or "transparency" in opened.info:
            rgba = opened.convert("RGBA")
            flat = Image.new("RGB", rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.getchannel("A"))
            picture = flat
        else:
            picture = opened.convert("RGB")
    picture.thumbnail((THUMB_SIDE, THUMB_SIDE))
    out = io.BytesIO()
    picture.save(out, format="JPEG", quality=THUMB_QUALITY)
    return out.getvalue()


@router.get("/api/datasets/{dataset_id}/versions/{version}/image")
def get_image(
    dataset_id: int,
    version: int,
    datasets: Datasets,
    settings: Config,
    guard: Guarded,
    path: Annotated[str, Query(max_length=1024)],
    size: Annotated[Literal["thumb", "full"], Query()] = "thumb",
) -> Response:
    """One image of an image dataset: a small JPEG preview, or the original file."""
    guard.dataset(dataset_id, Action.READ)
    record = datasets.get_dataset(dataset_id)
    if record is None:
        raise ApiError(404, "dataset.not_found", {"id": dataset_id})
    if record["kind"] != "image":
        raise ApiError(409, "dataset.not_image", {"id": dataset_id})
    found = datasets.find_version(dataset_id, version)
    if found is None:
        raise ApiError(404, "dataset.version_not_found", {"id": dataset_id, "version": version})
    images_dir = settings.datasets_dir / str(dataset_id) / f"v{version}" / "images"
    target = _image_file(images_dir, path)
    media = MEDIA_TYPES.get(target.suffix.lower()) if target is not None else None
    if target is None or media is None:
        raise ApiError(404, "image.not_found", {"path": path})
    headers = {"Cache-Control": "private, max-age=3600"}
    if size == "full":
        return FileResponse(target, media_type=media, headers=headers)
    try:
        data = _thumbnail(target)
    except (OSError, Image.DecompressionBombError) as error:
        raise ApiError(404, "image.not_found", {"path": path}) from error
    return Response(data, media_type="image/jpeg", headers=headers)


@router.get("/api/files/folders", response_model=list[FolderOut])
def server_folders(settings: Config, principal: CurrentPrincipal) -> list[FolderOut]:
    """The folders an image import may read, so one can be picked from a list."""
    if not principal.can_edit_somewhere():
        raise ApiError(403, "auth.forbidden")
    return [FolderOut.model_validate(f) for f in list_folders(settings.files_roots)]
