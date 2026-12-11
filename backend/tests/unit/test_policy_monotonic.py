"""Property test: a higher project role never has fewer rights; admin is always allowed."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from mltp.access.policy import Action, Decision, GlobalRole, ProjectRole, decide

# Role order defined here on purpose (not imported from policy.RANK): viewer < editor < owner.
ORDER = [ProjectRole.VIEWER, ProjectRole.EDITOR, ProjectRole.OWNER]
LEVEL = {role: i for i, role in enumerate(ORDER)}

global_roles = st.sampled_from(list(GlobalRole))
project_roles = st.sampled_from(ORDER)
actions = st.sampled_from(list(Action))


# Feature: roles-projects, Property 2: role ที่สูงกว่าไม่มีสิทธิ์น้อยกว่า
# **Validates: Requirements 6.1, 6.2, 6.3, 6.4**
@settings(max_examples=200)
@given(g=global_roles, a=project_roles, b=project_roles, action=actions)
def test_higher_role_never_has_fewer_rights(
    g: GlobalRole, a: ProjectRole, b: ProjectRole, action: Action
) -> None:
    if LEVEL[a] >= LEVEL[b] and decide(g, b, action) is Decision.ALLOW:
        assert decide(g, a, action) is Decision.ALLOW


# Feature: roles-projects, Property 2: role ที่สูงกว่าไม่มีสิทธิ์น้อยกว่า
# **Validates: Requirements 6.1, 6.2, 6.3, 6.4**
@settings(max_examples=200)
@given(role=st.one_of(st.none(), project_roles), action=actions)
def test_admin_is_always_allowed(role: ProjectRole | None, action: Action) -> None:
    assert decide(GlobalRole.ADMIN, role, action) is Decision.ALLOW
