import { can } from '#lib/access.js';
import type { GlobalRole } from '#lib/api/auth.js';
import { auth } from '#lib/auth.svelte.js';
import { projects } from '#lib/projects.svelte.js';

/** The signed-in user's global role. When logins are off everyone acts as an admin. */
function globalRole(): GlobalRole | null {
  if (auth.phase === 'open') return 'admin';
  if (auth.phase === 'in') return auth.user?.role ?? null;
  return null;
}

/** May the user change things (upload, train, delete) in the selected project? */
export const canEdit = (): boolean => can(globalRole(), projects.role, 'edit');

/** May the user manage the selected project (settings, members)? */
export const canManage = (): boolean => can(globalRole(), projects.role, 'manage');
