"""Saved connectors. The secret part is encrypted before it is stored."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, delete, func, insert, select, update

from mltp.connectors.crypto import SecretBox
from mltp.connectors.tables import connectors

Record = dict[str, Any]


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value else None


def secret_fields(kind: str, secret: dict[str, Any]) -> list[str]:
    """The names of what is stored in the secret, never the values."""
    if kind == "rest_api":
        return sorted(
            [f"header:{k}" for k in secret.get("headers", {})]
            + [f"param:{k}" for k in secret.get("params", {})]
        )
    return sorted(k for k, v in secret.items() if v)


class ConnectorService:
    def __init__(
        self, engine: Engine, box: SecretBox, clock: Callable[[], datetime] = _utcnow
    ) -> None:
        self.engine = engine
        self.box = box
        self._now = clock

    def create(
        self,
        *,
        name: str,
        kind: str,
        config: dict[str, Any],
        secret: dict[str, Any],
        project_id: int,
        created_by: str | None = None,
    ) -> int:
        with self.engine.begin() as conn:
            key = conn.execute(
                insert(connectors).values(
                    name=name,
                    project_id=project_id,
                    kind=kind,
                    config=config,
                    secret=self.box.seal(secret) if secret else None,
                    created_by=created_by,
                    created_at=self._now(),
                )
            ).inserted_primary_key
        if key is None:
            raise RuntimeError("insert did not return a primary key")
        return int(key[0])

    def delete(self, connector_id: int) -> bool:
        with self.engine.begin() as conn:
            return (
                conn.execute(delete(connectors).where(connectors.c.id == connector_id)).rowcount > 0
            )

    def attach_dataset(self, connector_id: int, dataset_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(connectors)
                .where(connectors.c.id == connector_id)
                .values(dataset_id=dataset_id)
            )

    def mark_fetched(self, connector_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(connectors)
                .where(connectors.c.id == connector_id)
                .values(last_fetched_at=self._now())
            )

    def get_internal(self, connector_id: int) -> tuple[Record, dict[str, Any]] | None:
        """The connector and its decrypted secret. For the server side only."""
        with self.engine.connect() as conn:
            row = (
                conn.execute(select(connectors).where(connectors.c.id == connector_id))
                .mappings()
                .first()
            )
        if row is None:
            return None
        return dict(row), self.box.open(row["secret"])

    def _public(self, row: Any) -> Record:
        secret = self.box.open(row["secret"])
        return {
            "id": row["id"],
            "name": row["name"],
            "project_id": row["project_id"],
            "kind": row["kind"],
            "config": row["config"],
            "secret_fields": secret_fields(row["kind"], secret),
            "dataset_id": row["dataset_id"],
            "created_at": _aware(row["created_at"]),
            "last_fetched_at": _aware(row["last_fetched_at"]),
        }

    def get(self, connector_id: int) -> Record | None:
        with self.engine.connect() as conn:
            row = (
                conn.execute(select(connectors).where(connectors.c.id == connector_id))
                .mappings()
                .first()
            )
        return self._public(row) if row else None

    def list(
        self, limit: int = 100, offset: int = 0, project_ids: set[int] | None = None
    ) -> tuple[list[Record], int]:
        """``project_ids`` None means no filter; an empty set gives an empty page, no query."""
        if project_ids is not None and not project_ids:
            return [], 0
        where = [] if project_ids is None else [connectors.c.project_id.in_(sorted(project_ids))]
        with self.engine.connect() as conn:
            total = conn.execute(
                select(func.count()).select_from(connectors).where(*where)
            ).scalar_one()
            rows = conn.execute(
                select(connectors)
                .where(*where)
                .order_by(connectors.c.id.desc())
                .limit(limit)
                .offset(offset)
            )
            return [self._public(r) for r in rows.mappings().all()], int(total)
