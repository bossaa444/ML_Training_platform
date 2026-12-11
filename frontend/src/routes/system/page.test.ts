import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Stats } from '#lib/api/auth.js';
import { auth } from '#lib/auth.svelte.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

const api = vi.hoisted(() => ({
  getStats: vi.fn(),
  listUsers: vi.fn(),
  createUser: vi.fn(),
  updateUser: vi.fn(),
  changePassword: vi.fn(),
  getAuthStatus: vi.fn()
}));
vi.mock('#lib/api/auth.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/auth.js')>()),
  ...api
}));

const GB = 1024 ** 3;
const stats = (overrides: Partial<Stats> = {}): Stats => ({
  version: '0.1.0',
  cpu: { percent: 37.4, cores: 12 },
  memory: { total_bytes: 16 * GB, used_bytes: 4 * GB, percent: 25 },
  disk: {
    total_bytes: 500 * GB,
    used_bytes: 100 * GB,
    free_bytes: 400 * GB,
    kept_bytes: { datasets: 2 * GB, uploads: 0, runs: 1024 ** 2, predictions: 0, tmp: 0 },
    database_bytes: 4096
  },
  gpus: [],
  queue: { queued: 1, running: 2, succeeded: 3, failed: 0, cancelled: 0 },
  ...overrides
});

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  auth.phase = 'open';
  api.getStats.mockResolvedValue(stats());
  api.listUsers.mockResolvedValue([]);
});

describe('System page', () => {
  it('shows the processor, memory, disk and the queue', async () => {
    render(Page);

    expect((await screen.findAllByText('37%')).length).toBeGreaterThan(0);
    expect(screen.getByText('12 cores')).toBeInTheDocument();
    expect(screen.getByText('4 GB of 16 GB in use')).toBeInTheDocument();
    expect(screen.getByText('400 GB free of 500 GB')).toBeInTheDocument();
    expect(screen.getByText('No NVIDIA graphics card was found.')).toBeInTheDocument();
    expect(screen.getByText('Datasets').closest('tr')).toHaveTextContent('2 GB');
    expect(screen.queryByText('Accounts')).toBeNull(); // logins are off, so no accounts
  });

  it('shows a graphics card with how much of it is in use', async () => {
    api.getStats.mockResolvedValue(
      stats({
        gpus: [{ name: 'RTX 3050', memory_mb: 4096, memory_used_mb: 1024, utilization_percent: 61 }]
      })
    );
    render(Page);

    expect(await screen.findByText('RTX 3050')).toBeInTheDocument();
    expect(screen.getByText('1 GB of 4 GB in use · 61% busy')).toBeInTheDocument();
  });

  it('offers a retry when the state cannot be read', async () => {
    api.getStats.mockRejectedValue(new ApiError(0, 'api.unreachable'));
    render(Page);

    expect(await screen.findByText('Could not read the state of the server.')).toBeInTheDocument();
  });

  it('lists accounts and adds another one when someone is logged in', async () => {
    auth.phase = 'in';
    auth.user = { id: 1, username: 'somchai', created_at: null, last_login_at: null };
    api.listUsers.mockResolvedValue([
      { id: 1, username: 'somchai', created_at: null, last_login_at: '2026-12-09T10:00:00Z' },
      { id: 2, username: 'malee', created_at: null, last_login_at: null }
    ]);
    api.createUser.mockResolvedValue({
      id: 3,
      username: 'ploy',
      created_at: null,
      last_login_at: null
    });
    render(Page);

    expect(await screen.findByText('malee')).toBeInTheDocument();
    expect(screen.getByText('has not logged in yet')).toBeInTheDocument();
    const form = screen.getByRole('heading', { name: 'Add an account', level: 3 }).closest('form');
    expect(form).not.toBeNull();
    const inside = form as HTMLElement;
    await fireEvent.input(inside.querySelector('input[type=text]') as HTMLElement, {
      target: { value: 'ploy' }
    });
    await fireEvent.input(inside.querySelector('input[type=password]') as HTMLElement, {
      target: { value: 'long-enough-pass' }
    });
    await fireEvent.click(inside.querySelector('button') as HTMLElement);

    await waitFor(() => expect(api.createUser).toHaveBeenCalledWith('ploy', 'long-enough-pass'));
    expect(await screen.findByText('The account ploy was added.')).toBeInTheDocument();
  });

  it('shows why an account could not be added', async () => {
    auth.phase = 'in';
    api.createUser.mockRejectedValue(new ApiError(409, 'auth.username_taken', {}));
    render(Page);
    const heading = await screen.findByRole('heading', { name: 'Add an account', level: 3 });
    const inside = heading.closest('form') as HTMLElement;
    await fireEvent.input(inside.querySelector('input[type=text]') as HTMLElement, {
      target: { value: 'malee' }
    });
    await fireEvent.input(inside.querySelector('input[type=password]') as HTMLElement, {
      target: { value: 'long-enough-pass' }
    });

    await fireEvent.click(inside.querySelector('button') as HTMLElement);

    expect(await screen.findByText('That user name is already used.')).toBeInTheDocument();
  });

  describe('accounts for an admin', () => {
    const person = (id: number, username: string, extra = {}) => ({
      id,
      username,
      role: 'member' as const,
      disabled: false,
      created_at: null,
      last_login_at: null,
      ...extra
    });

    beforeEach(() => {
      auth.phase = 'in';
      auth.user = person(1, 'somchai', { role: 'admin' });
      api.listUsers.mockResolvedValue([
        person(1, 'somchai', { role: 'admin' }),
        person(2, 'malee'),
        person(3, 'ploy', { disabled: true })
      ]);
    });

    it('shows the role and status of every account', async () => {
      render(Page);

      const malee = (await screen.findByText('malee')).closest('li') as HTMLElement;
      expect(malee).toHaveTextContent('Member');
      expect(malee).toHaveTextContent('Active');
      const ploy = screen.getByText('ploy').closest('li') as HTMLElement;
      expect(ploy).toHaveTextContent('Disabled');
      expect(screen.getByText('somchai').closest('li')).toHaveTextContent('Admin');
    });

    it('makes a member an admin and disables or enables an account', async () => {
      api.updateUser.mockResolvedValue(person(2, 'malee'));
      render(Page);
      const malee = (await screen.findByText('malee')).closest('li') as HTMLElement;

      await fireEvent.click(within(malee).getByRole('button', { name: 'Make admin' }));
      await waitFor(() => expect(api.updateUser).toHaveBeenCalledWith(2, { role: 'admin' }));
      await fireEvent.click(within(malee).getByRole('button', { name: 'Disable' }));
      await waitFor(() => expect(api.updateUser).toHaveBeenCalledWith(2, { disabled: true }));
      const ploy = screen.getByText('ploy').closest('li') as HTMLElement;
      await fireEvent.click(within(ploy).getByRole('button', { name: 'Enable' }));
      await waitFor(() => expect(api.updateUser).toHaveBeenCalledWith(3, { disabled: false }));
      const root = screen.getByText('somchai').closest('li') as HTMLElement;
      await fireEvent.click(within(root).getByRole('button', { name: 'Make member' }));
      await waitFor(() => expect(api.updateUser).toHaveBeenCalledWith(1, { role: 'member' }));
    });

    it('says why the last admin cannot be changed', async () => {
      api.updateUser.mockRejectedValue(new ApiError(409, 'users.last_admin', {}));
      render(Page);
      const root = (await screen.findByText('somchai')).closest('li') as HTMLElement;

      await fireEvent.click(within(root).getByRole('button', { name: 'Make member' }));

      expect(
        await screen.findByText('There must be at least one active admin.')
      ).toBeInTheDocument();
    });

    it('creates an account with the chosen role', async () => {
      api.createUser.mockResolvedValue(person(4, 'ann', { role: 'admin' }));
      render(Page);
      const heading = await screen.findByRole('heading', { name: 'Add an account', level: 3 });
      const form = heading.closest('form') as HTMLElement;
      await fireEvent.input(form.querySelector('input[type=text]') as HTMLElement, {
        target: { value: 'ann' }
      });
      await fireEvent.input(form.querySelector('input[type=password]') as HTMLElement, {
        target: { value: 'long-enough-pass' }
      });
      await fireEvent.change(within(form).getByRole('combobox'), { target: { value: 'admin' } });

      await fireEvent.click(form.querySelector('button') as HTMLElement);

      await waitFor(() =>
        expect(api.createUser).toHaveBeenCalledWith('ann', 'long-enough-pass', 'admin')
      );
    });
  });

  it('shows a member no role controls', async () => {
    auth.phase = 'in';
    auth.user = { id: 2, username: 'malee', role: 'member', created_at: null, last_login_at: null };
    api.listUsers.mockResolvedValue([
      { id: 1, username: 'somchai', created_at: null, last_login_at: null },
      { id: 2, username: 'malee', created_at: null, last_login_at: null }
    ]);
    render(Page);

    expect(await screen.findByText('somchai')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Make admin' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Disable' })).toBeNull();
    expect(screen.queryByText('Role of the new account')).toBeNull();
  });
});
