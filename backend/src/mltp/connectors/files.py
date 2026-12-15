"""Files on this server that a connector may read: only inside the folders the admin allows."""

from pathlib import Path

from mltp.connectors.errors import ConnectorError

TABLE_SUFFIXES = {".csv", ".tsv", ".txt", ".parquet", ".xlsx", ".json", ".jsonl", ".ndjson"}
DATABASE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
LIST_LIMIT = 2000


def resolve_inside(roots: list[Path], root: int, relative: str, suffixes: set[str]) -> Path:
    """The real path of ``relative`` inside allowed folder number ``root``.

    The name is joined to the folder and resolved first (``..`` and links are followed), and only
    then compared with the folder, so no spelling of a path can step outside it.
    """
    if not 0 <= root < len(roots):
        raise ConnectorError("connector.path_not_allowed")
    if not relative or "\x00" in relative:
        raise ConnectorError("connector.path_not_allowed")
    asked = Path(relative)
    if asked.is_absolute() or asked.drive or asked.root:
        raise ConnectorError("connector.path_not_allowed")
    base = roots[root].resolve()
    target = (base / asked).resolve()
    if target != base and not target.is_relative_to(base):
        raise ConnectorError("connector.path_not_allowed")
    if target.suffix.lower() not in suffixes:
        raise ConnectorError("connector.file_type_not_supported", {"allowed": sorted(suffixes)})
    if not target.is_file():
        raise ConnectorError("connector.file_not_found")
    return target


def list_files(roots: list[Path], suffixes: set[str] | None = None) -> list[dict[str, object]]:
    """The files a connector could read, as ``{"root", "path", "bytes"}``."""
    wanted = suffixes or TABLE_SUFFIXES | DATABASE_SUFFIXES
    found: list[dict[str, object]] = []
    for index, root in enumerate(roots):
        base = root.resolve()
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if len(found) >= LIST_LIMIT:
                return found
            try:
                real = path.resolve()
                if not (path.is_file() and real.is_relative_to(base)):
                    continue
                if path.suffix.lower() in wanted:
                    found.append(
                        {
                            "root": index,
                            "path": path.relative_to(base).as_posix(),
                            "bytes": path.stat().st_size,
                        }
                    )
            except OSError:
                continue
    return found


FOLDER_DEPTH = 3


def resolve_folder(roots: list[Path], root_index: int, relative: str) -> Path:
    """The real path of the folder ``relative`` inside allowed folder number ``root_index``.

    ``""`` and ``"."`` mean the allowed folder itself. The check is the same as for files: join,
    resolve, then compare with the allowed folder.
    """
    if not 0 <= root_index < len(roots):
        raise ConnectorError("connector.path_not_allowed")
    if "\x00" in relative:
        raise ConnectorError("connector.path_not_allowed")
    asked = Path(relative or ".")
    if asked.is_absolute() or asked.drive or asked.root:
        raise ConnectorError("connector.path_not_allowed")
    base = roots[root_index].resolve()
    target = (base / asked).resolve()
    if target != base and not target.is_relative_to(base):
        raise ConnectorError("connector.path_not_allowed")
    if not target.is_dir():
        raise ConnectorError("connector.file_not_found")
    return target


def list_folders(roots: list[Path]) -> list[dict[str, object]]:
    """The folders an image import could read, as ``{"root", "path"}``; ``""`` is the root."""
    found: list[dict[str, object]] = []
    for index, root in enumerate(roots):
        base = root.resolve()
        if not base.is_dir():
            continue
        pending: list[tuple[Path, int]] = [(base, 0)]
        while pending:
            folder, depth = pending.pop(0)
            if len(found) >= LIST_LIMIT:
                return found
            rel = "" if folder == base else folder.relative_to(base).as_posix()
            found.append({"root": index, "path": rel})
            if depth >= FOLDER_DEPTH:
                continue
            try:
                children = sorted(p for p in folder.iterdir() if p.is_dir())
            except OSError:
                continue
            for child in children:
                try:
                    if child.is_symlink() and not child.resolve().is_relative_to(base):
                        continue
                    pending.append((child, depth + 1))
                except OSError:
                    continue
    return found
