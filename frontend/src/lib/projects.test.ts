import { beforeEach, describe, expect, it, vi } from 'vitest';

const api = vi.hoisted(() => ({ listProjects: vi.fn() }));
vi.mock('#lib/api/projects.js', () => api);

import { PROJECT_KEY, pickProject, projects } from './projects.svelte';

const project = (id: number, role = 'owner') => ({
  id,
  name: `p${id}`,
  role,
  created_at: '2025-01-01T00:00:00Z'
});

describe('pickProject', () => {
  it('keeps the remembered project while it is visible', () => {
    expect(pickProject(2, [1, 2, 3])).toBe(2);
  });
  it('falls back to the first when the remembered one is gone', () => {
    expect(pickProject(9, [4, 5])).toBe(4);
  });
  it('returns null when nothing is visible', () => {
    expect(pickProject(2, [])).toBeNull();
    expect(pickProject(null, [])).toBeNull();
  });
  it('picks the first when nothing is remembered', () => {
    expect(pickProject(null, [7, 8])).toBe(7);
  });
});

describe('projects', () => {
  beforeEach(() => {
    localStorage.clear();
    projects.reset();
    api.listProjects.mockReset();
  });

  it('stores the choice in localStorage on select', () => {
    projects.select(5);
    expect(projects.current).toBe(5);
    expect(localStorage.getItem(PROJECT_KEY)).toBe('5');
  });

  it('restores the remembered project on load', async () => {
    localStorage.setItem(PROJECT_KEY, '2');
    api.listProjects.mockResolvedValue([project(1), project(2, 'viewer')]);
    await projects.load();
    expect(projects.current).toBe(2);
    expect(projects.role).toBe('viewer');
    expect(projects.loading).toBe(false);
  });

  it('moves to the first project when the remembered one is not visible', async () => {
    localStorage.setItem(PROJECT_KEY, '99');
    api.listProjects.mockResolvedValue([project(3), project(4)]);
    await projects.load();
    expect(projects.current).toBe(3);
    expect(localStorage.getItem(PROJECT_KEY)).toBe('3');
  });

  it('has no current project and no role when none is visible', async () => {
    localStorage.setItem(PROJECT_KEY, '2');
    api.listProjects.mockResolvedValue([]);
    await projects.load();
    expect(projects.current).toBeNull();
    expect(projects.role).toBeNull();
    expect(localStorage.getItem(PROJECT_KEY)).toBeNull();
  });
});
