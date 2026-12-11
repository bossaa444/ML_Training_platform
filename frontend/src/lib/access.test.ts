import { describe, expect, it } from 'vitest';
import { can, type Action, type ProjectRole } from './access';

const actions: Action[] = ['read', 'edit', 'manage'];

// The same table as the backend's decide(): rows are project roles, columns are read/edit/manage.
const member: Record<ProjectRole, [boolean, boolean, boolean]> = {
  viewer: [true, false, false],
  editor: [true, true, false],
  owner: [true, true, true]
};

describe('can', () => {
  it.each(actions)('lets an admin %s, with or without a project role', (action) => {
    expect(can('admin', null, action)).toBe(true);
    expect(can('admin', 'viewer', action)).toBe(true);
  });

  it.each(actions)('stops a member with no project role from doing %s', (action) => {
    expect(can('member', null, action)).toBe(false);
  });

  for (const [role, row] of Object.entries(member) as [ProjectRole, boolean[]][]) {
    actions.forEach((action, i) => {
      it(`member ${role} ${action} -> ${row[i]}`, () => {
        expect(can('member', role, action)).toBe(row[i]);
      });
    });
  }

  it('treats an unknown global role as a member', () => {
    expect(can(null, 'owner', 'manage')).toBe(true);
    expect(can(undefined, null, 'read')).toBe(false);
  });
});
