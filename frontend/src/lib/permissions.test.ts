import { beforeEach, describe, expect, it } from 'vitest';
import type { User } from '#lib/api/auth.js';
import { auth } from '#lib/auth.svelte.js';
import { canEdit, canManage } from '#lib/permissions.svelte.js';
import { projects } from '#lib/projects.svelte.js';

const NOW = '2026-12-09T10:00:00Z';
const user = (role: 'admin' | 'member') => ({ id: 1, username: 'u', role }) as User;

beforeEach(() => {
  projects.list = [
    { id: 1, name: 'A', role: 'viewer', created_at: NOW },
    { id: 2, name: 'B', role: 'editor', created_at: NOW },
    { id: 3, name: 'C', role: 'owner', created_at: NOW }
  ];
  projects.current = 1;
});

describe('permissions', () => {
  it('treats everyone as an admin when logins are off', () => {
    auth.phase = 'open';
    projects.current = null;
    expect(canEdit()).toBe(true);
    expect(canManage()).toBe(true);
  });

  it('lets a viewer read only', () => {
    auth.phase = 'in';
    auth.user = user('member');
    expect(canEdit()).toBe(false);
    expect(canManage()).toBe(false);
  });

  it('lets an editor edit but not manage, and an owner do both', () => {
    auth.phase = 'in';
    auth.user = user('member');
    projects.current = 2;
    expect([canEdit(), canManage()]).toEqual([true, false]);
    projects.current = 3;
    expect([canEdit(), canManage()]).toEqual([true, true]);
  });

  it('lets an admin do anything, and nobody act without a project', () => {
    auth.phase = 'in';
    auth.user = user('admin');
    expect(canEdit()).toBe(true);
    auth.user = user('member');
    projects.current = null;
    expect(canEdit()).toBe(false);
  });
});
