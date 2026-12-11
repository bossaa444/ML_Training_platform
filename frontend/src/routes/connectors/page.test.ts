import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Connector } from '#lib/api/connectors.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { projects } from '#lib/projects.svelte.js';
import Page from './+page.svelte';

const api = vi.hoisted(() => ({
  listConnectors: vi.fn(),
  listServerFiles: vi.fn(),
  createConnector: vi.fn(),
  testConnector: vi.fn(),
  fetchConnector: vi.fn(),
  deleteConnector: vi.fn()
}));
vi.mock('#lib/api/connectors.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/connectors.js')>()),
  ...api
}));

const connector = (overrides: Partial<Connector> = {}): Connector => ({
  id: 3,
  name: 'orders',
  kind: 'database',
  config: { dialect: 'sqlite', database: 'shop.db', query: 'SELECT 1' },
  secret_fields: [],
  dataset_id: null,
  created_at: '2026-12-09T10:00:00Z',
  last_fetched_at: null,
  ...overrides
});

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  projects.current = 1;
  api.listConnectors.mockResolvedValue({ total: 0, items: [] });
  api.listServerFiles.mockResolvedValue([
    { root: 0, path: 'shop.db', bytes: 10 },
    { root: 0, path: 'sensors.csv', bytes: 10 }
  ]);
});

describe('Connectors page', () => {
  it('explains what to do when there are none', async () => {
    render(Page);

    expect(await screen.findByText('No connections yet')).toBeInTheDocument();
  });

  it('shows where each connection reads from and what it keeps secret, never the secret', async () => {
    api.listConnectors.mockResolvedValue({
      total: 1,
      items: [
        connector({
          name: 'crm',
          kind: 'rest_api',
          config: { url: 'https://api.test/v1/items?x=1' },
          secret_fields: ['header:Authorization']
        })
      ]
    });
    render(Page);

    expect(await screen.findByRole('heading', { name: 'crm' })).toBeInTheDocument();
    expect(screen.getByText('api.test/v1/items')).toBeInTheDocument();
    expect(screen.getByText(/header:Authorization/)).toBeInTheDocument();
    expect(screen.getByText(/Last import:\s*Never/)).toBeInTheDocument();
  });

  it('saves a new SQLite connection with the file and query, then lists it', async () => {
    api.createConnector.mockResolvedValue(connector());
    render(Page);
    await screen.findByText('No connections yet');

    await fireEvent.click(screen.getByRole('button', { name: 'New connection' }));
    await fireEvent.input(screen.getByLabelText('Name'), { target: { value: 'orders' } });
    await fireEvent.change(screen.getByLabelText('Database file'), {
      target: { value: '0|shop.db' }
    });
    await fireEvent.input(screen.getByLabelText(/^Query/), { target: { value: 'SELECT 1' } });
    api.listConnectors.mockResolvedValue({ total: 1, items: [connector()] });
    await fireEvent.click(screen.getByRole('button', { name: 'Save the connection' }));

    await waitFor(() => expect(api.createConnector).toHaveBeenCalledTimes(1));
    expect(api.createConnector).toHaveBeenCalledWith(
      {
        name: 'orders',
        kind: 'database',
        config: { dialect: 'sqlite', root: 0, database: 'shop.db', query: 'SELECT 1' },
        secret: {}
      },
      1
    );
    expect(await screen.findByRole('heading', { name: 'orders' })).toBeInTheDocument();
  });

  it('says what is missing instead of sending an incomplete form', async () => {
    render(Page);
    await screen.findByText('No connections yet');

    await fireEvent.click(screen.getByRole('button', { name: 'New connection' }));
    await fireEvent.click(screen.getByRole('button', { name: 'Save the connection' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a name.');
    expect(api.createConnector).not.toHaveBeenCalled();
  });

  it('shows a translated reason when the server refuses a connection', async () => {
    api.createConnector.mockRejectedValue(
      new ApiError(422, 'connector.query_not_read_only', { reason: 'not_select' })
    );
    render(Page);
    await screen.findByText('No connections yet');
    await fireEvent.click(screen.getByRole('button', { name: 'New connection' }));
    await fireEvent.input(screen.getByLabelText('Name'), { target: { value: 'x' } });
    await fireEvent.change(screen.getByLabelText('Database file'), {
      target: { value: '0|shop.db' }
    });
    await fireEvent.input(screen.getByLabelText(/^Query/), { target: { value: 'DELETE FROM t' } });

    await fireEvent.click(screen.getByRole('button', { name: 'Save the connection' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Only a single read-only SELECT query is allowed.'
    );
  });

  it('shows the first rows when a connection is tested', async () => {
    api.listConnectors.mockResolvedValue({ total: 1, items: [connector()] });
    api.testConnector.mockResolvedValue({
      columns: ['id', 'amount'],
      rows: [
        [1, 2.5],
        [2, null]
      ]
    });
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Test' }));

    expect(await screen.findByText('It works. These are the first rows.')).toBeInTheDocument();
    const table = screen.getByRole('table');
    expect(within(table).getByText('amount')).toBeInTheDocument();
    expect(within(table).getByText('2.5')).toBeInTheDocument();
    expect(api.testConnector).toHaveBeenCalledWith(3);
  });

  it('starts an import and links to the dataset it will fill', async () => {
    api.listConnectors.mockResolvedValue({ total: 1, items: [connector()] });
    api.fetchConnector.mockResolvedValue({ job_id: 9, dataset_id: 12, version: 1 });
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Import data' }));

    expect(await screen.findByText('Import started as version 1.')).toBeInTheDocument();
    const links = screen.getAllByRole('link', { name: 'Open the dataset' });
    expect(links.some((a) => a.getAttribute('href')?.endsWith('/datasets/12'))).toBe(true);
  });

  it('shows why a test failed, in words', async () => {
    api.listConnectors.mockResolvedValue({ total: 1, items: [connector()] });
    api.testConnector.mockRejectedValue(
      new ApiError(422, 'connector.rest_status', { status: 401 })
    );
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Test' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The web API answered with an error status.'
    );
  });

  it('asks before deleting, and deletes only after the second click', async () => {
    api.listConnectors.mockResolvedValue({ total: 1, items: [connector()] });
    api.deleteConnector.mockResolvedValue(undefined);
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Delete' }));
    expect(api.deleteConnector).not.toHaveBeenCalled();
    expect(screen.getByText(/Delete orders\?/)).toBeInTheDocument();
    api.listConnectors.mockResolvedValue({ total: 0, items: [] });
    await fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));

    await waitFor(() => expect(api.deleteConnector).toHaveBeenCalledWith(3));
    expect(await screen.findByText('No connections yet')).toBeInTheDocument();
  });

  it('offers a retry when the list cannot be loaded', async () => {
    api.listConnectors.mockRejectedValue(new ApiError(0, 'api.unreachable'));
    render(Page);

    expect(await screen.findByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });
});
