from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, Response

from mltp.access.guard import Guarded
from mltp.access.policy import Action, ProjectRole
from mltp.access.principal import CurrentPrincipal
from mltp.access.projects import ProjectError, ProjectService
from mltp.access.schemas import MemberIn, MemberOut, MemberRole, ProjectIn, ProjectOut
from mltp.core.errors import ApiError

router = APIRouter(prefix="/api", tags=["projects"])

STATUS = {
    "project.name_taken": 409,
    "project.name_invalid": 422,
    "project.not_empty": 409,
    "project.already_member": 409,
    "project.last_owner": 409,
    "project.not_found": 404,
    "project.member_not_found": 404,
    "users.not_found": 404,
}


def get_project_service(request: Request) -> ProjectService:
    return cast(ProjectService, request.app.state.project_service)


Projects = Annotated[ProjectService, Depends(get_project_service)]


def _refuse(error: ProjectError) -> ApiError:
    return ApiError(STATUS.get(error.code, 422), error.code, error.params)


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(service: Projects, principal: CurrentPrincipal) -> list[ProjectOut]:
    return [ProjectOut.model_validate(p) for p in service.list_for(principal)]


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, service: Projects, principal: CurrentPrincipal) -> ProjectOut:
    """Any active user may create a project and becomes its owner."""
    try:
        project = service.create(body.name, principal.user_id, principal.username)
    except ProjectError as error:
        raise _refuse(error) from error
    return ProjectOut.model_validate(project)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int, service: Projects, principal: CurrentPrincipal, guard: Guarded
) -> ProjectOut:
    guard.project(project_id, Action.READ)
    try:
        return ProjectOut.model_validate(service.get(project_id, principal))
    except ProjectError as error:
        raise _refuse(error) from error


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def rename_project(
    project_id: int,
    body: ProjectIn,
    service: Projects,
    principal: CurrentPrincipal,
    guard: Guarded,
) -> ProjectOut:
    guard.project(project_id, Action.MANAGE)
    try:
        service.rename(project_id, body.name)
        return ProjectOut.model_validate(service.get(project_id, principal))
    except ProjectError as error:
        raise _refuse(error) from error


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, service: Projects, guard: Guarded) -> Response:
    guard.project(project_id, Action.MANAGE)
    try:
        service.delete(project_id)
    except ProjectError as error:
        raise _refuse(error) from error
    return Response(status_code=204)


@router.get("/projects/{project_id}/members", response_model=list[MemberOut])
def list_members(project_id: int, service: Projects, guard: Guarded) -> list[MemberOut]:
    guard.project(project_id, Action.READ)
    try:
        return [MemberOut.model_validate(m) for m in service.members(project_id)]
    except ProjectError as error:
        raise _refuse(error) from error


@router.post("/projects/{project_id}/members", response_model=MemberOut, status_code=201)
def add_member(project_id: int, body: MemberIn, service: Projects, guard: Guarded) -> MemberOut:
    guard.project(project_id, Action.MANAGE)
    try:
        member = service.add_member(project_id, body.user_id, ProjectRole(body.role))
    except ProjectError as error:
        raise _refuse(error) from error
    return MemberOut.model_validate(member)


@router.patch("/projects/{project_id}/members/{user_id}", response_model=MemberOut)
def set_member_role(
    project_id: int, user_id: int, body: MemberRole, service: Projects, guard: Guarded
) -> MemberOut:
    guard.project(project_id, Action.MANAGE)
    try:
        member = service.set_member_role(project_id, user_id, ProjectRole(body.role))
    except ProjectError as error:
        raise _refuse(error) from error
    return MemberOut.model_validate(member)


@router.delete("/projects/{project_id}/members/{user_id}", status_code=204)
def remove_member(project_id: int, user_id: int, service: Projects, guard: Guarded) -> Response:
    guard.project(project_id, Action.MANAGE)
    try:
        service.remove_member(project_id, user_id)
    except ProjectError as error:
        raise _refuse(error) from error
    return Response(status_code=204)
