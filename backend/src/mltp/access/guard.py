"""Per-resource permission checks. Each method finds the owning project with one query,
asks ``decide()`` and raises the existing not-found code or ``auth.forbidden``."""

from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy import Engine, Select, select

from mltp.access.policy import Action, Decision, decide
from mltp.access.principal import CurrentPrincipal, Principal
from mltp.connectors.tables import connectors
from mltp.core.errors import ApiError
from mltp.datasets.tables import datasets
from mltp.jobs.tables import jobs
from mltp.training.tables import experiments, runs


class Guard:
    def __init__(self, engine: Engine, principal: Principal) -> None:
        self._engine = engine
        self._principal = principal

    def _check(self, project_id: int | None, action: Action, code: str, resource_id: int) -> None:
        # A job without a project has no role to match, so only an admin passes.
        role = self._principal.role_in(project_id) if project_id is not None else None
        decision = decide(self._principal.global_role, role, action)
        if decision is Decision.NOT_FOUND:
            raise ApiError(404, code, {"id": resource_id})
        if decision is Decision.FORBIDDEN:
            raise ApiError(403, "auth.forbidden")

    def _find(self, query: Select[int | None], code: str, resource_id: int) -> int | None:
        with self._engine.connect() as conn:
            row = conn.execute(query).first()
        if row is None:
            raise ApiError(404, code, {"id": resource_id})
        return None if row[0] is None else int(row[0])

    def _guard(self, query: Select[int | None], code: str, rid: int, action: Action) -> int:
        project_id = self._find(query, code, rid)
        self._check(project_id, action, code, rid)
        return cast(int, project_id)

    def project(self, project_id: int, action: Action) -> None:
        self._check(project_id, action, "project.not_found", project_id)

    def dataset(self, dataset_id: int, action: Action) -> int:
        query = select(datasets.c.project_id).where(datasets.c.id == dataset_id)
        return self._guard(query, "dataset.not_found", dataset_id, action)

    def experiment(self, experiment_id: int, action: Action) -> int:
        query = (
            select(datasets.c.project_id)
            .select_from(experiments.join(datasets, experiments.c.dataset_id == datasets.c.id))
            .where(experiments.c.id == experiment_id)
        )
        return self._guard(query, "training.experiment_not_found", experiment_id, action)

    def run(self, run_id: int, action: Action) -> int:
        query = (
            select(datasets.c.project_id)
            .select_from(
                runs.join(experiments, runs.c.experiment_id == experiments.c.id).join(
                    datasets, experiments.c.dataset_id == datasets.c.id
                )
            )
            .where(runs.c.id == run_id)
        )
        return self._guard(query, "training.run_not_found", run_id, action)

    def connector(self, connector_id: int, action: Action) -> int:
        query = select(connectors.c.project_id).where(connectors.c.id == connector_id)
        return self._guard(query, "connector.not_found", connector_id, action)

    def job(self, job_id: int, action: Action) -> int | None:
        """Project id of the job, or ``None`` for a job without a project (admin only)."""
        query = select(jobs.c.project_id).where(jobs.c.id == job_id)
        project_id = self._find(query, "job.not_found", job_id)
        self._check(project_id, action, "job.not_found", job_id)
        return project_id


def _engine(request: Request) -> Engine:
    return cast(Engine, request.app.state.engine)


def get_guard(request: Request, principal: CurrentPrincipal) -> Guard:
    return Guard(_engine(request), principal)


Guarded = Annotated[Guard, Depends(get_guard)]
