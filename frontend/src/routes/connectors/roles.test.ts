import { render, screen, waitFor } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { User } from '#lib/api/auth.js';
import type { Connector } from '#lib/api/connectors.js';
import { auth } from '#lib/auth.svelte.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { projects } from '#lib/projects.svelte.js';
import Page from './+page.svelte';

const api = vi.hoisted(() => ({ listConnectors: vi.fn(), listServerFiles: vi.fn() }));
vi.mock('#lib/api/connectors.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/connectors.js')>()),
  ...api
}));

const NOW = '2026-12-09T10:00:00Z';
const connector: Connector = {
  id: 3,
  name: 'orders',
  kind: 'database',
  config: { dialect: 'sqlite', database: 'shop.db', query: 'SELECT 1' },
  secret_fields: [],
  dataset_id: null,
  created_at: NOW,
  last_fetched_at: null
};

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
  api.listServerFiles.mockResolvedValue([]);
  api.listConnectors.mockResolvedValue({ total: 1, items: [connector] });
});

describe('Connectors page by role', () => {
  it('shows a viewer the connection but none of the controls', async () => {
    signIn('viewer');
    render(Page);

    expect(await screen.findByRole('heading', { name: 'orders' })).toBeInTheDocument();
    for (const name of ['New connection', 'Test', 'Import data', 'Delete']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
    }
  });

  it('gives an editor the create, test, import and delete controls', async () => {
    signIn('editor');
    render(Page);

    await screen.findByRole('heading', { name: 'orders' });
    for (const name of ['New connection', 'Test', 'Import data', 'Delete']) {
      expect(screen.getByRole('button', { name })).toBeInTheDocument();
    }
  });

  it('asks for the connections of the selected project and reloads on a change', async () => {
    signIn('editor');
    render(Page);
    await waitFor(() => expect(api.listConnectors).toHaveBeenCalledWith(1));

    projects.select(2);
    flushSync();

    await waitFor(() => expect(api.listConnectors).toHaveBeenLastCalledWith(2));
  });
});
