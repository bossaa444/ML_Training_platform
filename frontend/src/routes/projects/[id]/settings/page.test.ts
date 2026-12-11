import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Member, Project } from '#lib/api/projects.js';
import { auth } from '#lib/auth.svelte.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '5' }, url: new URL('http://localhost/projects/5/settings') }
}));
const nav = vi.hoisted(() => ({ goto: vi.fn() }));
vi.mock('$app/navigation', () => nav);

const api = vi.hoisted(() => ({
  getProject: vi.fn(),
  renameProject: vi.fn(),
  deleteProject: vi.fn(),
  listMembers: vi.fn(),
  addMember: vi.fn(),
  setMemberRole: vi.fn(),
  removeMember: vi.fn()
}));
vi.mock('#lib/api/projects.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/projects.js')>()),
  ...api
}));
const authApi = vi.hoisted(() => ({ listUsers: vi.fn() }));
vi.mock('#lib/api/auth.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/auth.js')>()),
  ...authApi
}));
const state = vi.hoisted(() => ({ load: vi.fn() }));
vi.mock('#lib/projects.svelte.js', () => ({ projects: { load: state.load } }));

const project = (role: Project['role'] = 'owner'): Project => ({
  id: 5,
  name: 'Shop',
  role,
  created_at: '2026-12-09T10:00:00Z'
});
const members: Member[] = [
  { user_id: 1, username: 'somchai', role: 'owner', disabled: false },
  { user_id: 2, username: 'malee', role: 'viewer', disabled: true }
];
const users = [1, 2, 3].map((id) => ({
  id,
  username: ['', 'somchai', 'malee', 'ploy'][id],
  created_at: null,
  last_login_at: null
}));

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  auth.phase = 'in';
  auth.user = { id: 1, username: 'somchai', role: 'member', created_at: null, last_login_at: null };
  api.getProject.mockResolvedValue(project());
  api.listMembers.mockResolvedValue(members);
  authApi.listUsers.mockResolvedValue(users);
  state.load.mockResolvedValue(undefined);
});

describe('Project settings page', () => {
  it('lists the members with their role and a disabled badge', async () => {
    render(Page);

    const row = (await screen.findByText('malee')).closest('tr') as HTMLElement;
    expect(within(row).getByText('Disabled')).toBeInTheDocument();
    expect(within(row).getByRole('combobox')).toHaveValue('viewer');
    expect(api.listMembers).toHaveBeenCalledWith(5);
  });

  it('saves a role change as soon as it is picked', async () => {
    api.setMemberRole.mockResolvedValue({ ...members[1], role: 'editor' });
    render(Page);
    const row = (await screen.findByText('malee')).closest('tr') as HTMLElement;

    await fireEvent.change(within(row).getByRole('combobox'), { target: { value: 'editor' } });

    await waitFor(() => expect(api.setMemberRole).toHaveBeenCalledWith(5, 2, 'editor'));
  });

  it('shows why a role could not be changed', async () => {
    api.setMemberRole.mockRejectedValue(new ApiError(409, 'project.last_owner', {}));
    render(Page);
    const row = (await screen.findByText('somchai')).closest('tr') as HTMLElement;

    await fireEvent.change(within(row).getByRole('combobox'), { target: { value: 'viewer' } });

    expect(await screen.findByText('A project must keep at least one owner.')).toBeInTheDocument();
  });

  it('asks before removing a member', async () => {
    api.removeMember.mockResolvedValue(undefined);
    render(Page);
    const row = (await screen.findByText('malee')).closest('tr') as HTMLElement;

    await fireEvent.click(within(row).getByRole('button', { name: 'Remove' }));
    expect(api.removeMember).not.toHaveBeenCalled();
    expect(screen.getByText('Remove malee from this project?')).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));

    await waitFor(() => expect(api.removeMember).toHaveBeenCalledWith(5, 2));
  });

  it('adds a user who is not a member yet', async () => {
    api.addMember.mockResolvedValue({
      user_id: 3,
      username: 'ploy',
      role: 'editor',
      disabled: false
    });
    render(Page);
    const form = (await screen.findByRole('heading', { name: 'Add member', level: 3 })).closest(
      'form'
    ) as HTMLElement;
    const [user, role] = within(form).getAllByRole('combobox');
    // somchai and malee are members already
    expect(within(user).queryByRole('option', { name: 'malee' })).toBeNull();

    await fireEvent.change(user, { target: { value: '3' } });
    await fireEvent.change(role, { target: { value: 'viewer' } });
    await fireEvent.click(within(form).getByRole('button', { name: 'Add member' }));

    await waitFor(() => expect(api.addMember).toHaveBeenCalledWith(5, 3, 'viewer'));
  });

  it('renames the project and reloads the project list', async () => {
    api.renameProject.mockResolvedValue({ ...project(), name: 'Shop 2' });
    render(Page);
    const input = await screen.findByDisplayValue('Shop');

    await fireEvent.input(input, { target: { value: 'Shop 2' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(api.renameProject).toHaveBeenCalledWith(5, 'Shop 2'));
    await waitFor(() => expect(state.load).toHaveBeenCalled());
  });

  it('shows the error when the name is taken', async () => {
    api.renameProject.mockRejectedValue(new ApiError(409, 'project.name_taken', {}));
    render(Page);
    await screen.findByDisplayValue('Shop');

    await fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    expect(await screen.findByText('This project name is already in use.')).toBeInTheDocument();
  });

  it('deletes the project after a confirm, reloads the list and goes home', async () => {
    api.deleteProject.mockResolvedValue(undefined);
    render(Page);
    await screen.findByDisplayValue('Shop');

    await fireEvent.click(screen.getByRole('button', { name: 'Delete project' }));
    expect(api.deleteProject).not.toHaveBeenCalled();
    await fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));

    await waitFor(() => expect(api.deleteProject).toHaveBeenCalledWith(5));
    await waitFor(() => expect(nav.goto).toHaveBeenCalled());
    expect(state.load).toHaveBeenCalled();
  });

  it('says so when the project still has data', async () => {
    api.deleteProject.mockRejectedValue(new ApiError(409, 'project.not_empty', {}));
    render(Page);
    await screen.findByDisplayValue('Shop');

    await fireEvent.click(screen.getByRole('button', { name: 'Delete project' }));
    await fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));

    expect(
      await screen.findByText('The project still has data or jobs. Delete or move them first.')
    ).toBeInTheDocument();
    expect(nav.goto).not.toHaveBeenCalled();
  });

  it('is read-only for someone who is not an owner', async () => {
    api.getProject.mockResolvedValue(project('editor'));
    render(Page);

    expect(
      await screen.findByText('Only a project owner or an admin can change these settings.')
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Delete project' })).toBeNull();
    expect(api.listMembers).not.toHaveBeenCalled();
  });

  it('lets an admin manage a project they are not a member of', async () => {
    auth.user = { id: 9, username: 'root', role: 'admin', created_at: null, last_login_at: null };
    api.getProject.mockResolvedValue(project('viewer'));
    render(Page);

    expect(await screen.findByRole('button', { name: 'Delete project' })).toBeInTheDocument();
  });

  it('lets everyone manage when logins are off', async () => {
    auth.phase = 'open';
    auth.user = null;
    api.getProject.mockResolvedValue(project('viewer'));
    render(Page);

    expect(await screen.findByRole('button', { name: 'Save' })).toBeInTheDocument();
  });
});
