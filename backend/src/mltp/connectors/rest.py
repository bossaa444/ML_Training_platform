"""Read a table from a JSON web API: follow its pages and flatten what is nested."""

import json
from collections.abc import Iterator
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
import pandas as pd
from pydantic import BaseModel, Field

from mltp.connectors.errors import ConnectorError

MAX_PAGES = 5000
MAX_BODY_BYTES = 50 * 1024**2


class Pagination(BaseModel):
    type: Literal["none", "page", "offset", "cursor"] = "none"
    page_param: str = Field(default="page", max_length=100)
    offset_param: str = Field(default="offset", max_length=100)
    size_param: str | None = Field(default=None, max_length=100)
    page_size: int = Field(default=100, ge=1, le=100_000)
    start_page: int = Field(default=1, ge=0, le=1_000_000)
    cursor_param: str = Field(default="cursor", max_length=100)
    cursor_path: str | None = Field(default=None, max_length=500)  # where the next cursor is
    max_pages: int = Field(default=1000, ge=1, le=MAX_PAGES)


class RestConfig(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    params: dict[str, str] = Field(default_factory=dict, max_length=50)
    records_path: str | None = Field(default=None, max_length=500)  # "data.items"
    pagination: Pagination = Field(default_factory=Pagination)


def check_url(url: str) -> None:
    """Only web addresses, and no password inside the address (it would be stored in the clear)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConnectorError("connector.url_invalid")
    if parts.username or parts.password:
        raise ConnectorError("connector.url_has_credentials")


def dig(data: Any, path: str | None) -> Any:
    """The value at a dotted path such as ``data.items`` (or ``None`` if the path leads nowhere)."""
    if not path:
        return data
    for key in path.split("."):
        if isinstance(data, dict) and key in data:
            data = data[key]
        elif isinstance(data, list) and key.isdigit() and int(key) < len(data):
            data = data[int(key)]
        else:
            return None
    return data


def records_of(body: Any, path: str | None) -> list[dict[str, Any]]:
    found = dig(body, path)
    if isinstance(found, dict):
        found = [found]
    if not isinstance(found, list):
        raise ConnectorError("connector.rest_no_records")
    if not all(isinstance(item, dict) for item in found):
        raise ConnectorError("connector.rest_not_objects")
    return found


def flatten(records: list[dict[str, Any]]) -> pd.DataFrame:
    """One row per record; nested objects become ``parent.child`` columns, and lists become text."""
    frame = pd.json_normalize(records, sep=".")
    for name in frame.columns:
        column = frame[name]
        if column.dtype == object and column.map(lambda v: isinstance(v, list | dict)).any():
            frame[name] = column.map(
                lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, list | dict) else v
            )
    return frame


def _get(client: httpx.Client, url: str, params: dict[str, str]) -> Any:
    try:
        response = client.get(url, params=params)
    except httpx.TimeoutException as error:
        raise ConnectorError("connector.rest_timeout") from error
    except httpx.HTTPError as error:
        # the message of a network error can hold the address, and the address can hold a token
        raise ConnectorError("connector.rest_unreachable", detail=type(error).__name__) from error
    if response.status_code >= 400:
        raise ConnectorError("connector.rest_status", {"status": response.status_code})
    if len(response.content) > MAX_BODY_BYTES:
        raise ConnectorError("connector.rest_too_large")
    try:
        return response.json()
    except ValueError as error:
        raise ConnectorError("connector.rest_not_json") from error


def iter_pages(
    config: RestConfig,
    headers: dict[str, str],
    secret_params: dict[str, str],
    timeout: float,
) -> Iterator[list[dict[str, Any]]]:
    """The records of each page, until the API has no more."""
    check_url(config.url)
    paging = config.pagination
    base = {**config.params, **secret_params}
    with httpx.Client(headers=headers, timeout=timeout, follow_redirects=False) as client:
        page = paging.start_page
        offset = 0
        cursor: str | None = None
        for _ in range(paging.max_pages if paging.type != "none" else 1):
            params = dict(base)
            if paging.size_param and paging.type != "none":
                params[paging.size_param] = str(paging.page_size)
            if paging.type == "page":
                params[paging.page_param] = str(page)
            elif paging.type == "offset":
                params[paging.offset_param] = str(offset)
            elif paging.type == "cursor" and cursor is not None:
                params[paging.cursor_param] = cursor
            body = _get(client, config.url, params)
            records = records_of(body, config.records_path)
            if not records:
                return
            yield records
            if paging.type == "page":
                page += 1
            elif paging.type == "offset":
                offset += len(records)
            elif paging.type == "cursor":
                following = dig(body, paging.cursor_path)
                if following in (None, "", 0):
                    return
                cursor = str(following)
            if (
                paging.size_param
                and paging.type in ("page", "offset")
                and len(records) < paging.page_size
            ):
                return  # a short page is the last one


def iter_chunks(
    config: RestConfig,
    headers: dict[str, str],
    secret_params: dict[str, str],
    timeout: float,
    chunk_rows: int,
) -> Iterator[pd.DataFrame]:
    """Pages joined into tables of about ``chunk_rows`` rows."""
    waiting: list[dict[str, Any]] = []
    for records in iter_pages(config, headers, secret_params, timeout):
        waiting.extend(records)
        if len(waiting) >= chunk_rows:
            yield flatten(waiting)
            waiting = []
    if waiting:
        yield flatten(waiting)


def preview(
    config: RestConfig,
    headers: dict[str, str],
    secret_params: dict[str, str],
    timeout: float,
    rows: int = 5,
) -> pd.DataFrame:
    for records in iter_pages(config, headers, secret_params, timeout):
        return flatten(records[:rows])
    raise ConnectorError("connector.no_rows")
