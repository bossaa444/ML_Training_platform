import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Project } from '#lib/api/projects.js';
import { auth } from '#lib/auth.svelte.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { projects } from '#lib/projects.svelte.js';
import ProjectEmpty from './ProjectEmpty.svelte';
import ProjectSwitcher from './ProjectSwitcher.svelte';

const api = vi.hoisted(() => ({ listProjects: vi.fn(), createProject: vi.fn() }));
vi.mock('#lib/api/projects.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/projects.js')>()),
  ...api
}));

const project = (id: number, name: string, role: Project['role']): Project => ({
  id,
  name,
  role,
  created_at: '2026-12-09T10:00:00Z'
});

beforeEach(() => {
  vi.resetAllMocks();
  localStorage.clear();
  setLocale('en');
  projects.reset();
  projects.list = [project(1, 'Alpha', 'owner'), project(2, 'Beta', 'viewer')];
  projects.current = 1;
});

describe('ProjectSwitcher', () => {
  it('lists the projects with the role in each', () => {
    render(ProjectSwitcher);

    const options = screen.getAllByRole('option').map((o) => o.textContent);
    expect(options).toEqual(['Alpha · Owner', 'Beta · Viewer']);
  });

  it('selects the project that was picked', async () => {
    render(ProjectSwitcher);

    await fireEvent.change(screen.getByRole('combobox'), { target: { value: '2' } });

    expect(projects.current).toBe(2);
    expect(localStorage.getItem('mltp.project')).toBe('2');
  });

  it('links to the settings of the selected project for an owner', () => {
    render(ProjectSwitcher);

    const link = screen.getByRole('link', { name: 'Project settings' });
    expect(link.getAttribute('href')).toMatch(/\/projects\/1\/settings$/);
  });

  it('hides the settings link when the user only has a viewer role', () => {
    auth.phase = 'in';
    auth.user = { id: 5, username: 'v', role: 'member' } as typeof auth.user;
    projects.current = 2;
    render(ProjectSwitcher);

    expect(screen.queryByRole('link', { name: 'Project settings' })).not.toBeInTheDocument();
  });

  it('creates a project, reloads the list and selects the new one', async () => {
    api.createProject.mockResolvedValue(project(3, 'Gamma', 'owner'));
    api.listProjects.mockResolvedValue([
      project(1, 'Alpha', 'owner'),
      project(2, 'Beta', 'viewer'),
      project(3, 'Gamma', 'owner')
    ]);
    render(ProjectSwitcher);

    await fireEvent.click(screen.getByRole('button', { name: 'Create project' }));
    await fireEvent.input(screen.getByLabelText('Project name'), { target: { value: ' Gamma ' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Create' }));

    await waitFor(() => expect(projects.current).toBe(3));
    expect(api.createProject).toHaveBeenCalledWith('Gamma');
    expect(api.listProjects).toHaveBeenCalledTimes(1);
    expect(projects.list.map((p) => p.name)).toEqual(['Alpha', 'Beta', 'Gamma']);
  });

  it('shows why the project could not be created', async () => {
    api.createProject.mockRejectedValue(new ApiError(403, 'access.forbidden'));
    render(ProjectSwitcher);

    await fireEvent.click(screen.getByRole('button', { name: 'Create project' }));
    await fireEvent.input(screen.getByLabelText('Project name'), { target: { value: 'X' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Create' }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(projects.current).toBe(1);
  });
});

describe('ProjectEmpty', () => {
  it('explains there is no project and creates the first one', async () => {
    projects.list = [];
    projects.current = null;
    api.createProject.mockResolvedValue(project(7, 'First', 'owner'));
    api.listProjects.mockResolvedValue([project(7, 'First', 'owner')]);
    render(ProjectEmpty);

    expect(screen.getByRole('heading', { name: 'No projects yet' })).toBeInTheDocument();
    await fireEvent.input(screen.getByLabelText('Project name'), { target: { value: 'First' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Create' }));

    await waitFor(() => expect(projects.current).toBe(7));
    expect(api.createProject).toHaveBeenCalledWith('First');
  });
});
