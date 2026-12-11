import type { GlobalRole } from '#lib/api/auth.js';
import type { ProjectRole } from '#lib/api/projects.js';

export type { GlobalRole, ProjectRole };
export type Action = 'read' | 'edit' | 'manage';

const RANK: Record<ProjectRole, number> = { viewer: 1, editor: 2, owner: 3 };
const NEEDS: Record<Action, ProjectRole> = { read: 'viewer', edit: 'editor', manage: 'owner' };

/**
 * May this person do `action`? Mirrors `decide()` in backend/src/mltp/access/policy.py.
 * An admin may do anything; someone with no role in the project may do nothing there.
 * The server stays the judge; this only decides what the page shows.
 */
export function can(
  globalRole: GlobalRole | null | undefined,
  projectRole: ProjectRole | null | undefined,
  action: Action
): boolean {
  if (globalRole === 'admin') return true;
  if (!projectRole) return false;
  return RANK[projectRole] >= RANK[NEEDS[action]];
}
