import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Dataset, Version } from '#lib/api/datasets.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { projects } from '#lib/projects.svelte.js';
import Page from './+page.svelte';

const api = vi.hoisted(() => ({
  listDatasets: vi.fn(),
  uploadCsv: vi.fn()
}));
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

function version(overrides: Partial<Version> = {}): Version {
  return {
    id: 1,
    dataset_id: 1,
    version: 1,
    status: 'ready',
    original_filename: 'sensors.csv',
    source_bytes: 1000,
    encoding: 'utf-8',
    rows: 1200,
    columns: [
      { name: 'a', type: 'BIGINT' },
      { name: 'b', type: 'VARCHAR' }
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

function dataset(id: number, name: string, latest: Version | null = version()): Dataset {
  return { id, name, created_by: null, created_at: '2026-12-09T10:00:00Z', latest };
}

const list = (items: Dataset[]) =>
  api.listDatasets.mockResolvedValue({ items, total: items.length });
const csv = (name: string) => new File(['a,b\n1,2\n'], name, { type: 'text/csv' });

beforeEach(() => {
  vi.resetAllMocks();
  projects.current = 1;
  jobsApi.followJob.mockReturnValue(() => {});
  jobsApi.getSummary.mockResolvedValue({
    queued: 0,
    running: 0,
    succeeded: 0,
    failed: 0,
    cancelled: 0
  });
  setLocale('en');
});

describe('Datasets page', () => {
  it('shows an empty state when there are no datasets', async () => {
    list([]);
    render(Page);

    expect(await screen.findByText('No datasets yet')).toBeInTheDocument();
  });

  it('lists datasets with status, rows and columns', async () => {
    list([dataset(1, 'sensors')]);
    render(Page);

    const table = await screen.findByRole('table');
    expect(within(table).getByText('sensors')).toBeInTheDocument();
    expect(within(table).getByText('Ready')).toBeInTheDocument();
    expect(within(table).getByText('2')).toBeInTheDocument(); // two columns
  });

  it('offers a retry when the list cannot be loaded', async () => {
    api.listDatasets.mockRejectedValueOnce(new Error('down'));
    render(Page);

    expect(await screen.findByText(/Could not load datasets/)).toBeInTheDocument();
    list([]);
    await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('No datasets yet')).toBeInTheDocument();
  });

  it('shows the reason an import failed, and any warning', async () => {
    list([
      dataset(1, 'bad', version({ status: 'failed', error_code: 'dataset.csv_invalid' })),
      dataset(2, 'odd', version({ warnings: ['dataset.encoding_replaced'] }))
    ]);
    render(Page);

    expect(await screen.findByText(/Failed/)).toBeInTheDocument();
    expect(screen.getByText(/could not be read and were replaced/)).toBeInTheDocument();
  });

  it('uploads a chosen file with the encoding picked under More options', async () => {
    list([]);
    api.uploadCsv.mockResolvedValue({ dataset_id: 1, version_id: 1, job_id: 1 });
    const { container } = render(Page);
    await screen.findByText('No datasets yet');

    await fireEvent.change(screen.getByRole('combobox'), { target: { value: 'cp874' } });
    const input = container.querySelector('input[type=file]') as HTMLInputElement;
    await fireEvent.change(input, { target: { files: [csv('thai.csv')] } });

    await waitFor(() => expect(api.uploadCsv).toHaveBeenCalledTimes(1));
    const [file, options] = api.uploadCsv.mock.calls[0];
    expect(file.name).toBe('thai.csv');
    expect(options.encoding).toBe('cp874');
    expect(options.projectId).toBe(1);
    await waitFor(() => expect(api.listDatasets.mock.calls.length).toBeGreaterThan(1));
  });

  it('refuses a non-CSV file without sending it', async () => {
    list([]);
    const { container } = render(Page);
    await screen.findByText('No datasets yet');

    const input = container.querySelector('input[type=file]') as HTMLInputElement;
    await fireEvent.change(input, { target: { files: [new File(['x'], 'notes.xlsx')] } });

    expect(await screen.findByText(/Not uploaded/)).toBeInTheDocument();
    expect(api.uploadCsv).not.toHaveBeenCalled();
  });

  it('shows a translated message when the server rejects the upload', async () => {
    list([]);
    api.uploadCsv.mockRejectedValue(new ApiError(413, 'dataset.too_large', { limit_bytes: 1024 }));
    const { container } = render(Page);
    await screen.findByText('No datasets yet');

    const input = container.querySelector('input[type=file]') as HTMLInputElement;
    await fireEvent.change(input, { target: { files: [csv('big.csv')] } });

    expect(await screen.findByText(/larger than the .* limit/)).toBeInTheDocument();
  });

  it('shows progress for a file being imported and cancels its job', async () => {
    list([
      dataset(
        3,
        'big',
        version({
          status: 'processing',
          rows: null,
          columns: null,
          size_bytes: null,
          job: { id: 77, status: 'running', progress: 0.5, stage: 'convert' }
        })
      )
    ]);
    jobsApi.cancelJob.mockResolvedValue({});
    render(Page);

    const aside = await screen.findByRole('complementary');
    await fireEvent.click(within(aside).getByRole('button', { name: 'Cancel' }));

    await waitFor(() => expect(jobsApi.cancelJob).toHaveBeenCalledWith(77));
  });

  it('shows the drop overlay while files are dragged over and uploads on drop', async () => {
    list([]);
    api.uploadCsv.mockResolvedValue({ dataset_id: 1, version_id: 1, job_id: 1 });
    render(Page);
    await screen.findByText('No datasets yet');

    const file = csv('dropped.csv');
    await fireEvent.dragEnter(window, { dataTransfer: { types: ['Files'], files: [file] } });
    expect(await screen.findByText('Drop CSV files to upload')).toBeInTheDocument();

    await fireEvent.drop(window, { dataTransfer: { types: ['Files'], files: [file] } });
    await waitFor(() => expect(api.uploadCsv).toHaveBeenCalledTimes(1));
    expect(screen.queryByText('Drop CSV files to upload')).not.toBeInTheDocument();
  });
});
