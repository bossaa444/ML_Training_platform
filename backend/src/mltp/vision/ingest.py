"""The ``ingest_images`` job: turn an image zip or server folder into a dataset version.

Every accepted image is copied to ``<datasets_dir>/<dataset>/v<n>/images/<class_index>/<k>.<ext>``
(``_`` for unlabeled images), so the version no longer depends on its source. A Manifest
(``data.parquet``) lists the images: path, label, width, height, bytes.
"""

import contextlib
import json
import os
import shutil
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, cast

import duckdb
from pydantic import BaseModel, Field

from mltp.connectors.errors import ConnectorError
from mltp.connectors.files import resolve_folder
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext, JobFailure
from mltp.vision.archive import (
    CHUNK_BYTES,
    EntryUnreadable,
    LimitState,
    list_entries,
    open_archive,
    write_entry,
)
from mltp.vision.errors import ArchiveError, VisionError
from mltp.vision.images import ImageSkip, inspect
from mltp.vision.layout import Layout, check_minimums, parse_layout

CHUNK_ROWS = 50_000
CHECK_EVERY = 50
COPY_START = 0.05
COPY_END = 0.90
ENCODING_NONE = "n/a"
UNLABELED_DIR = "_"
EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "BMP": ".bmp", "WEBP": ".webp"}
COLUMNS = [
    {"name": "path", "type": "VARCHAR"},
    {"name": "label", "type": "VARCHAR"},
    {"name": "width", "type": "BIGINT"},
    {"name": "height", "type": "BIGINT"},
    {"name": "bytes", "type": "BIGINT"},
]


class ZipSource(BaseModel):
    kind: Literal["zip"]
    path: str


class FolderSource(BaseModel):
    kind: Literal["folder"]
    root: int = Field(ge=0)
    path: str = ""


class IngestImagesParams(BaseModel):
    version_id: int
    source: Annotated[ZipSource | FolderSource, Field(discriminator="kind")]


@dataclass
class _Stored:
    path: str  # relative to images/, posix
    label: str | None
    width: int
    height: int
    size: int


def warning_for(reason: str, count: int) -> str:
    """One warning per skip reason: ``image.skipped.<reason>:<count>``."""
    return f"image.skipped.{reason}:{count}"


def _folder_names(base: Path, limit: int) -> list[str]:
    """Relative posix paths of regular files below ``base``; links are never followed."""
    names: list[str] = []
    pending = [base]
    while pending:
        folder = pending.pop()
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    names.append(Path(entry.path).relative_to(base).as_posix())
                    if len(names) > limit:
                        raise ArchiveError("image.too_many_files", {"max": limit})
    return names


def _copy_stream(src: Path, dest: Path, limit: LimitState) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with src.open("rb") as reader, dest.open("xb") as out:
            while chunk := reader.read(CHUNK_BYTES):
                limit.add(len(chunk))
                written += len(chunk)
                out.write(chunk)
    except OSError as exc:
        dest.unlink(missing_ok=True)
        raise EntryUnreadable(str(exc)) from exc
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return written


def _remove_tree(*paths: Path) -> None:
    for path in paths:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)


def _write_manifest(
    rows: Iterator[_Stored],
    out: Path,
    spool: Path,
    settings_memory: str,
    tmp_dir: Path,
    tick: Callable[[int], None],
) -> int:
    """Write the Manifest in chunks through an on-disk scratch table; returns the row count."""
    spool.parent.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    con = duckdb.connect(
        str(spool), config={"memory_limit": settings_memory, "temp_directory": str(tmp_dir)}
    )
    count = 0
    try:
        con.execute(
            "CREATE TABLE manifest (path VARCHAR, label VARCHAR, "
            "width BIGINT, height BIGINT, bytes BIGINT)"
        )
        buffer: list[tuple[str, str | None, int, int, int]] = []

        def flush() -> None:
            if buffer:
                con.executemany("INSERT INTO manifest VALUES (?, ?, ?, ?, ?)", buffer)
                buffer.clear()

        for item in rows:
            buffer.append((item.path, item.label, item.width, item.height, item.size))
            count += 1
            if len(buffer) >= CHUNK_ROWS:
                flush()
                tick(count)
        flush()
        target = part.as_posix().replace("'", "''")
        con.execute(f"COPY manifest TO '{target}' (FORMAT PARQUET)")  # noqa: S608
    finally:
        con.close()
    part.replace(out)
    return count


def run_ingest_images(ctx: JobContext, params: IngestImagesParams) -> dict[str, Any]:
    settings = ctx.settings
    service = DatasetService(ctx.engine)
    version = service.get_version(params.version_id)
    if version is None:
        raise JobFailure("dataset.version_not_found", str(params.version_id))

    source = params.source
    temp_zip = Path(source.path) if isinstance(source, ZipSource) else None
    version_dir = settings.datasets_dir / str(version["dataset_id"]) / f"v{version['version']}"
    images_dir = version_dir / "images"
    out = version_dir / "data.parquet"
    spool = settings.tmp_dir / f"ingest_images_{params.version_id}.duckdb"

    def clean() -> None:
        _remove_tree(
            images_dir,
            out,
            out.with_name(out.name + ".part"),
            spool,
            spool.with_name(spool.name + ".wal"),
        )
        with contextlib.suppress(OSError):
            version_dir.rmdir()

    try:
        dataset = _kind_of(ctx, version["dataset_id"])
        if dataset != "image":
            raise JobFailure("dataset.version_not_found", "not an image dataset")
        ctx.log(f"importing images from a {source.kind} ({version['original_filename']})")
        ctx.progress(0.01, "scan")
        clean()  # a retried job starts from nothing

        limit = LimitState(settings.image_max_uncompressed_bytes)
        archive = None
        folder: Path | None = None
        skipped: Counter[str] = Counter()
        try:
            if isinstance(source, ZipSource):
                archive = open_archive(Path(source.path), max_files=settings.image_max_files)
                entries, unsafe = list_entries(archive)
                skipped.update(unsafe)
                names = [e.name for e in entries]
                by_name = {e.name: e.info for e in entries}
            else:
                try:
                    folder = resolve_folder(settings.files_roots, source.root, source.path)
                except ConnectorError as error:
                    raise VisionError(error.code, error.params) from error
                names = _folder_names(folder, settings.image_max_files)
                by_name = {}

            layout = parse_layout(names)
            skipped.update(layout.skipped)
            check_minimums(layout)
            ctx.log(f"{len(layout.accepted)} candidate images, layout: {layout.kind}")

            labels = sorted({label for label in layout.accepted.values() if label is not None})
            class_dir = {label: str(index) for index, label in enumerate(labels)}
            order = sorted(layout.accepted)
            stored: list[_Stored] = []
            counters: Counter[str] = Counter()
            ctx.progress(COPY_START, "copy")
            for done, name in enumerate(order, start=1):
                label = layout.accepted[name]
                directory = UNLABELED_DIR if label is None else class_dir[label]
                temp_name = f"{directory}/{counters[directory] + 1}.part"
                temp_path = images_dir / temp_name
                try:
                    if archive is not None:
                        write_entry(
                            cast("Any", archive), by_name[name], images_dir, temp_name, limit
                        )
                    elif folder is not None:
                        _copy_stream(folder / name, temp_path, limit)
                    with temp_path.open("rb") as handle:
                        info = inspect(handle, settings.image_max_pixels)
                except EntryUnreadable:
                    skipped["corrupt"] += 1
                    continue
                except ImageSkip as skip:
                    temp_path.unlink(missing_ok=True)
                    skipped[skip.reason] += 1
                    continue
                counters[directory] += 1
                final_name = f"{directory}/{counters[directory]}{EXTENSIONS[info.format]}"
                temp_path.replace(images_dir / final_name)
                stored.append(
                    _Stored(
                        final_name,
                        label,
                        info.width,
                        info.height,
                        (images_dir / final_name).stat().st_size,
                    )
                )
                if done % CHECK_EVERY == 0:
                    ctx.progress(COPY_START + (COPY_END - COPY_START) * done / len(order), "copy")
        finally:
            if archive is not None:
                archive.close()

        # Some images may have been dropped: the rules must hold for what was really kept.
        kept = Layout(kind=layout.kind, accepted={s.path: s.label for s in stored})
        check_minimums(kept)

        ctx.progress(COPY_END, "manifest")
        total = sum(s.size for s in stored)
        rows = _write_manifest(
            iter(stored),
            out,
            spool,
            settings.duckdb_memory_limit,
            settings.tmp_dir,
            lambda n: ctx.progress(COPY_END + 0.08 * n / max(len(stored), 1), "manifest"),
        )
        warnings = [warning_for(reason, n) for reason, n in sorted(skipped.items()) if n]
        service.mark_ready(
            params.version_id,
            parquet_path=str(out),
            rows=rows,
            columns=COLUMNS,
            size_bytes=total,
            encoding=ENCODING_NONE,
            types_inferred=False,
            warnings=warnings,
        )
        ctx.log(f"done: {rows} images, {len(labels)} classes, {sum(skipped.values())} skipped")
        try:
            service.attach_profile_job(
                params.version_id, ctx.enqueue("profile_dataset", {"version_id": params.version_id})
            )
        except Exception as error:
            ctx.log(f"could not queue the profile: {error}")
        return {
            "dataset_id": version["dataset_id"],
            "version_id": params.version_id,
            "images": rows,
            "classes": len(labels),
        }
    except JobCancelled:
        clean()
        service.mark_failed(params.version_id, None, None, status="cancelled")
        raise
    except VisionError as problem:
        clean()
        detail = json.dumps(problem.params) if problem.params else None
        service.mark_failed(params.version_id, problem.code, detail)
        raise JobFailure(problem.code, detail) from problem
    except JobFailure as failure:
        clean()
        service.mark_failed(params.version_id, failure.code, failure.detail)
        raise
    except Exception as error:
        clean()
        detail = f"{type(error).__name__}: {error}"
        service.mark_failed(params.version_id, "dataset.ingest_failed", detail)
        raise JobFailure("dataset.ingest_failed", detail) from error
    finally:
        if temp_zip is not None:
            temp_zip.unlink(missing_ok=True)


def _kind_of(ctx: JobContext, dataset_id: int) -> str | None:
    service = DatasetService(ctx.engine)
    record = service.get_dataset(dataset_id)
    return None if record is None else str(record["kind"])
