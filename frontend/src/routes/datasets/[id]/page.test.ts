import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type {
  DatasetDetail,
  Profile,
  ProfileState,
  RowsPage,
  RowsQuery,
  Version
} from '#lib/api/datasets.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '4' }, url: new URL('http://localhost/datasets/4') }
}));

const api = vi.hoisted(() => ({
  getDataset: vi.fn(),
  getRows: vi.fn(),
  getProfile: vi.fn(),
  startProfile: vi.fn()
}));

vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...api
}));

function version(overrides: Partial<Version> = {}): Version {
  return {
    id: 1,
    dataset_id: 4,
    version: 1,
    status: 'ready',
    original_filename: 'sensors.csv',
    source_bytes: 1000,
    encoding: 'utf-8',
    rows: 500,
    columns: [
      { name: 'id', type: 'BIGINT' },
      { name: 'name', type: 'VARCHAR' },
      { name: 'score', type: 'DOUBLE' }
    ],
    size_bytes: 2048,
    types_inferred: true,
    warnings: [],
    source_version: null,
    recipe: null,
    error_code: null,
    error_detail: null,
    created_at: '2026-12-09T10:00:00Z',
    ready_at: '2026-12-09T10:00:05Z',
    job: null,
    ...overrides
  };
}

const detail = (v: Version = version()): DatasetDetail => ({
  id: 4,
  name: 'sensors',
  created_by: null,
  created_at: '2026-12-09T10:00:00Z',
  versions: [v]
});

function rowsFor(query: RowsQuery): RowsPage {
  const total = 500;
  const count = Math.max(0, Math.min(query.limit, total - query.offset));
  return {
    columns: ['id', 'name', 'score'],
    total,
    rows: Array.from({ length: count }, (_, i) => {
      const n = query.offset + i + 1;
      return [n, `item ${n}`, n % 7 === 0 ? null : n * 1.5];
    })
  };
}

const profile: Profile = {
  rows: 500,
  exact: true,
  columns: [
    {
      name: 'id',
      type: 'BIGINT',
      kind: 'numeric',
      count: 500,
      nulls: 0,
      null_ratio: 0,
      distinct: 500,
      min: 1,
      max: 500,
      mean: 250.5,
      std: 144.5,
      q25: 125,
      median: 250,
      q75: 375,
      histogram: { edges: [1, 250, 500], counts: [249, 251] }
    },
    {
      name: 'name',
      type: 'VARCHAR',
      kind: 'text',
      count: 480,
      nulls: 20,
      null_ratio: 0.04,
      distinct: 480,
      top: [{ value: 'item 1', count: 1 }]
    }
  ],
  correlation: {
    columns: ['id', 'score'],
    matrix: [
      [1, 0.5],
      [0.5, 1]
    ],
    truncated: false
  }
};

const profileState = (overrides: Partial<ProfileState> = {}): ProfileState => ({
  status: 'ready',
  progress: 1,
  error_code: null,
  job_id: null,
  profile,
  ...overrides
});

beforeEach(() => {
  vi.resetAllMocks();
  api.getDataset.mockResolvedValue(detail());
  api.getRows.mockImplementation((_id: number, _v: number, query: RowsQuery) =>
    Promise.resolve(rowsFor(query))
  );
  setLocale('en');
});

describe('Dataset page: data', () => {
  it('shows the dataset name, size and the first rows', async () => {
    render(Page);

    expect(await screen.findByText('sensors')).toBeInTheDocument();
    expect(screen.getByText(/500 rows · 3 columns/)).toBeInTheDocument();
    expect(await screen.findByText('item 1')).toBeInTheDocument();
    expect(api.getRows).toHaveBeenCalledWith(
      4,
      1,
      expect.objectContaining({ offset: 0, limit: 100, sort: null })
    );
  });

  it('shows empty cells as a word, not as blank space', async () => {
    api.getRows.mockResolvedValue({
      columns: ['id', 'name', 'score'],
      total: 1,
      rows: [[7, 'item 7', null]]
    });
    render(Page);

    expect(await screen.findByText('empty')).toBeInTheDocument();
  });

  it('sorts by a column when its header is clicked, then reverses, then clears', async () => {
    render(Page);
    await screen.findByText('item 1');

    const header = screen.getByRole('columnheader', { name: /score/ });
    await fireEvent.click(within(header).getByRole('button'));
    await waitFor(() =>
      expect(api.getRows).toHaveBeenLastCalledWith(
        4,
        1,
        expect.objectContaining({ sort: 'score', desc: false })
      )
    );
    expect(header).toHaveAttribute('aria-sort', 'ascending');

    await fireEvent.click(within(header).getByRole('button'));
    await waitFor(() =>
      expect(api.getRows).toHaveBeenLastCalledWith(
        4,
        1,
        expect.objectContaining({ sort: 'score', desc: true })
      )
    );
    expect(header).toHaveAttribute('aria-sort', 'descending');

    await fireEvent.click(within(header).getByRole('button'));
    await waitFor(() =>
      expect(api.getRows).toHaveBeenLastCalledWith(4, 1, expect.objectContaining({ sort: null }))
    );
    expect(header).toHaveAttribute('aria-sort', 'none');
  });

  it('applies a filter once it is complete and not before', async () => {
    render(Page);
    await screen.findByText('item 1');
    const before = api.getRows.mock.calls.length;

    await fireEvent.click(screen.getByRole('button', { name: 'Add filter' }));
    await new Promise((r) => setTimeout(r, 500));
    expect(api.getRows.mock.calls.length).toBe(before); // no value yet, nothing to send

    await fireEvent.change(screen.getByLabelText('Column'), { target: { value: 'id' } });
    await fireEvent.change(screen.getByLabelText('Condition'), { target: { value: 'gt' } });
    await fireEvent.input(screen.getByLabelText('Value'), { target: { value: '400' } });

    await waitFor(() =>
      expect(api.getRows).toHaveBeenLastCalledWith(
        4,
        1,
        expect.objectContaining({ filters: [{ column: 'id', op: 'gt', value: '400' }] })
      )
    );
  });

  it('says so when the server rejects a filter, and offers a retry', async () => {
    const { ApiError } = await import('#lib/api/client.js');
    api.getRows.mockRejectedValue(new ApiError(422, 'dataset.filter_invalid'));
    render(Page);

    expect(await screen.findByText(/does not fit its column/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('explains a dataset that is still importing', async () => {
    api.getDataset.mockResolvedValue(
      detail(
        version({
          status: 'processing',
          rows: null,
          columns: null,
          job: { id: 3, status: 'running', progress: 0.4, stage: 'convert' }
        })
      )
    );
    render(Page);

    expect(await screen.findByText('This dataset is still being imported.')).toBeInTheDocument();
    expect(screen.queryByRole('tab')).not.toBeInTheDocument();
  });

  it('explains a dataset whose import failed', async () => {
    api.getDataset.mockResolvedValue(
      detail(version({ status: 'failed', error_code: 'dataset.csv_invalid', columns: null }))
    );
    render(Page);

    expect(await screen.findByText(/could not be imported/)).toBeInTheDocument();
    expect(api.getRows).not.toHaveBeenCalled();
  });

  it('offers a retry when the dataset cannot be loaded', async () => {
    api.getDataset.mockRejectedValueOnce(new Error('down'));
    render(Page);

    expect(await screen.findByText('Could not load this dataset.')).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('sensors')).toBeInTheDocument();
  });
});

describe('Dataset page: column summary', () => {
  async function openSummary() {
    render(Page);
    await screen.findByText('item 1');
    await fireEvent.click(screen.getByRole('tab', { name: 'Column summary' }));
  }

  it('lists every column with its missing share, and details for the chosen one', async () => {
    api.getProfile.mockResolvedValue(profileState());
    await openSummary();

    const table = await screen.findByRole('table', { name: 'Column summary' });
    expect(within(table).getByText('name')).toBeInTheDocument();
    expect(within(table).getByText('4%')).toBeInTheDocument();

    // the first column is shown in the side panel until another is chosen
    const panel = screen.getByRole('complementary');
    expect(within(panel).getByText('Median')).toBeInTheDocument();

    await fireEvent.click(within(table).getByRole('button', { name: /name/ }));
    expect(await within(panel).findByText('Most common values')).toBeInTheDocument();
  });

  it('shows the correlation grid', async () => {
    api.getProfile.mockResolvedValue(profileState());
    await openSummary();

    expect(await screen.findByText('Correlation between number columns')).toBeInTheDocument();
    expect(screen.getAllByText('0.50').length).toBeGreaterThan(0);
  });

  it('shows progress while the summary is being calculated', async () => {
    api.getProfile.mockResolvedValue(
      profileState({ status: 'processing', progress: 0.5, profile: null })
    );
    await openSummary();

    expect(await screen.findByText('Calculating the column summary…')).toBeInTheDocument();
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50');
  });

  it('lets the user start a summary that was never calculated', async () => {
    api.getProfile.mockResolvedValue(profileState({ status: 'none', profile: null }));
    api.startProfile.mockResolvedValue(
      profileState({ status: 'processing', progress: 0, profile: null })
    );
    await openSummary();

    await fireEvent.click(await screen.findByRole('button', { name: 'Calculate summary' }));

    await waitFor(() => expect(api.startProfile).toHaveBeenCalledWith(4, 1));
    expect(await screen.findByText('Calculating the column summary…')).toBeInTheDocument();
  });

  it('tells the user when the summary failed', async () => {
    api.getProfile.mockResolvedValue(
      profileState({
        status: 'failed',
        error_code: 'dataset.profile_failed',
        profile: null
      })
    );
    await openSummary();

    expect(
      await screen.findByText('The column summary could not be calculated.')
    ).toBeInTheDocument();
  });
});
