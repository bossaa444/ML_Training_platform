"""Property 1: decision table of mltp.access.policy.decide against an independent reference."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from mltp.access.policy import Action, Decision, GlobalRole, ProjectRole, decide

# Reference table written independently of RANK/NEEDS: the exact (project_role, action)
# pairs a member is allowed to perform. Account management is admin-only (Req 1.6, 4.7),
# so it never appears as a project action here.
_MEMBER_ALLOWED: frozenset[tuple[str, str]] = frozenset(
    {
        ("viewer", "read"),
        ("editor", "read"),
        ("editor", "edit"),
        ("owner", "read"),
        ("owner", "edit"),
        ("owner", "manage"),
    }
)


def _reference(global_role: str, project_role: str | None, action: str) -> str:
    if global_role == "admin":
        return "allow"
    if project_role is None:
        return "not_found"
    return "allow" if (project_role, action) in _MEMBER_ALLOWED else "forbidden"


# Feature: roles-projects, Property 1: ตารางการตัดสินสิทธิ์
# Validates: Requirements 1.6, 4.7, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6
@settings(max_examples=200)
@given(
    global_role=st.sampled_from(list(GlobalRole)),
    project_role=st.sampled_from([*ProjectRole, None]),
    action=st.sampled_from(list(Action)),
)
def test_decide_matches_reference_table(
    global_role: GlobalRole, project_role: ProjectRole | None, action: Action
) -> None:
    expected = _reference(
        global_role.value, None if project_role is None else project_role.value, action.value
    )
    assert decide(global_role, project_role, action) == Decision(expected)


def test_reference_table_covers_all_combinations() -> None:
    """Sanity check: the 2x4x3 input space is fully defined and every outcome is reachable."""
    outcomes = {
        _reference(g.value, None if p is None else p.value, a.value)
        for g in GlobalRole
        for p in [*ProjectRole, None]
        for a in Action
    }
    assert outcomes == {"allow", "not_found", "forbidden"}
