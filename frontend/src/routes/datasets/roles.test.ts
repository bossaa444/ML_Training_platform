import { render, screen, waitFor } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { User } from '#lib/api/auth.js';
import { auth } from '#lib/auth.svelte.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { projects } from '#lib/projects.svelte.js';
import Page from './+page.svelte';

const api = vi.hoisted(() => ({ listDatasets: vi.fn(), uploadCsv: vi.fn() }));
const jobsApi = vi.hoisted(() => ({
  cancelJob: vi.fn(),
  getSummary: vi.fn(),
  followJob: vi.fn(() => () => {})
}));
vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...api
}));
vi.mock('#lib/api/jobs.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/jobs.js')>()),
  ...jobsApi
}));

const NOW = '2026-12-09T10:00:00Z';

function signIn(role: 'viewer' | 'editor') {
  auth.phase = 'in';
  auth.user = { id: 4, username: 'sam', role: 'member' } as User;
  projects.list = [
    { id: 1, name: 'A', role, created_at: NOW },
    { id: 2, name: 'B', role: 'editor', created_at: NOW }
  ];
  projects.current = 1;
}

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  jobsApi.followJob.mockReturnValue(() => {});
  jobsApi.getSummary.mockResolvedValue({
    queued: 0,
    running: 0,
    succeeded: 0,
    failed: 0,
    cancelled: 0
  });
  api.listDatasets.mockResolvedValue({ items: [], total: 0 });
});

describe('Datasets page by role', () => {
  it('hides the upload controls from a viewer but still lists the datasets', async () => {
    signIn('viewer');
    render(Page);

    expect(await screen.findByText('No datasets yet')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Import data/ })).not.toBeInTheDocument();
    expect(screen.queryByText('Options')).not.toBeInTheDocument();
  });

  it('shows the import button to an editor', async () => {
    signIn('editor');
    render(Page);

    expect(await screen.findByRole('button', { name: /Import data/ })).toBeInTheDocument();
  });

  it('asks for the datasets of the selected project', async () => {
    signIn('editor');
    render(Page);

    await waitFor(() => expect(api.listDatasets).toHaveBeenCalledWith(50, 0, 1));
  });

  it('loads again when another project is picked', async () => {
    signIn('editor');
    render(Page);
    await waitFor(() => expect(api.listDatasets).toHaveBeenCalledTimes(1));

    projects.select(2);
    flushSync();

    await waitFor(() => expect(api.listDatasets).toHaveBeenLastCalledWith(50, 0, 2));
    expect(api.listDatasets).toHaveBeenCalledTimes(2);
  });
});
