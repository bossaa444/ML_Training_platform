import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Dataset } from '#lib/api/datasets.js';
import type { Job } from '#lib/api/jobs.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '2', run: '9' }, url: new URL('http://localhost/x') }
}));

const datasetsApi = vi.hoisted(() => ({ listDatasets: vi.fn() }));
vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...datasetsApi
}));

const jobsApi = vi.hoisted(() => ({ followJob: vi.fn(), cancelJob: vi.fn() }));
vi.mock('#lib/api/jobs.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/jobs.js')>()),
  ...jobsApi
}));

const servingApi = vi.hoisted(() => ({ getModel: vi.fn(), startBatchPredict: vi.fn() }));
vi.mock('#lib/api/serving.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/serving.js')>()),
  ...servingApi
}));

const dataset = (id: number, name: string, columns: string[]): Dataset =>
  ({
    id,
    name,
    latest: {
      version: 1,
      status: 'ready',
      rows: 500,
      columns: columns.map((c) => ({ name: c, type: 'DOUBLE' }))
    }
  }) as unknown as Dataset;

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  servingApi.getModel.mockResolvedValue({
    run_id: 9,
    model_id: 'random_forest',
    task: 'classification',
    target: 'colour',
    features: [
      { name: 'price', role: 'numeric' },
      { name: 'size', role: 'numeric' }
    ],
    classes: ['red', 'blue'],
    bytes: 2048,
    sha256: 'x'.repeat(64)
  });
  datasetsApi.listDatasets.mockResolvedValue({
    total: 2,
    items: [dataset(1, 'good', ['price', 'size', 'extra']), dataset(2, 'bad', ['price'])]
  });
  jobsApi.followJob.mockReturnValue(() => {});
});

describe('Predict page', () => {
  it('lists what the model needs and only lets a complete table be chosen', async () => {
    render(Page);

    expect(await screen.findByText('Columns the table must contain')).toBeInTheDocument();
    const bad = screen.getByRole('option', { name: /bad/ });
    expect(bad).toBeDisabled();
    expect(bad).toHaveTextContent('missing: size');
    expect(screen.getByRole('option', { name: /good/ })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Predict' })).toBeDisabled();
  });

  it('starts the job with the chosen options, follows it, and offers the download', async () => {
    servingApi.startBatchPredict.mockResolvedValue({ job_id: 31, dataset_id: 1, version: 1 });
    let push: (job: Job) => void = () => {};
    jobsApi.followJob.mockImplementation((_id: number, onJob: (job: Job) => void) => {
      push = onJob;
      return () => {};
    });
    render(Page);
    await screen.findByText('Columns the table must contain');

    await fireEvent.change(screen.getByRole('combobox'), { target: { value: '1' } });
    await fireEvent.click(screen.getByLabelText(/Parquet/));
    await fireEvent.click(screen.getByLabelText('Add the probability of each class'));
    await fireEvent.click(screen.getByRole('button', { name: 'Predict' }));

    await waitFor(() =>
      expect(servingApi.startBatchPredict).toHaveBeenCalledWith(9, {
        dataset_id: 1,
        version: 1,
        format: 'parquet',
        probabilities: true
      })
    );
    await waitFor(() => expect(jobsApi.followJob).toHaveBeenCalled());
    push({ id: 31, status: 'running', progress: 0.4, stage: 'predict' } as Job);
    expect(await screen.findByText('Predicting…', { selector: 'h2' })).toBeInTheDocument();

    push({ id: 31, status: 'succeeded', progress: 1, result: { rows: 500 } } as unknown as Job);
    expect(await screen.findByText('Done: 500 rows scored.')).toBeInTheDocument();
    const link = screen.getByRole('link', { name: 'Download the result' });
    expect(link).toHaveAttribute('href', '/api/predictions/31/download');
  });

  it('shows a failed prediction in the user language', async () => {
    render(Page);
    await screen.findByText('Columns the table must contain');
    await fireEvent.change(screen.getByRole('combobox'), { target: { value: '1' } });
    servingApi.startBatchPredict.mockResolvedValue({ job_id: 5, dataset_id: 1, version: 1 });
    let push: (job: Job) => void = () => {};
    jobsApi.followJob.mockImplementation((_id: number, onJob: (job: Job) => void) => {
      push = onJob;
      return () => {};
    });
    await fireEvent.click(screen.getByRole('button', { name: 'Predict' }));
    await waitFor(() => expect(jobsApi.followJob).toHaveBeenCalled());

    push({ id: 5, status: 'failed', error_code: 'training.model_corrupt' } as Job);

    expect(await screen.findByText('The prediction did not finish.')).toBeInTheDocument();
    expect(screen.getByText(/changed after training/)).toBeInTheDocument();
  });

  it('shows why the job could not be started', async () => {
    servingApi.startBatchPredict.mockRejectedValue(
      new ApiError(409, 'training.model_unavailable', { id: 9 })
    );
    render(Page);
    await screen.findByText('Columns the table must contain');
    await fireEvent.change(screen.getByRole('combobox'), { target: { value: '1' } });

    await fireEvent.click(screen.getByRole('button', { name: 'Predict' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('no finished model');
  });

  it('shows no picture controls for a table model', async () => {
    render(Page);

    await screen.findByText('Columns the table must contain');
    expect(screen.queryByText('Drop a picture here, or choose a file')).not.toBeInTheDocument();
    expect(screen.queryByText('Classify a whole picture dataset')).not.toBeInTheDocument();
  });

  it('links to the model file', async () => {
    render(Page);

    const link = await screen.findByRole('link', { name: 'Download the model file' });
    expect(link).toHaveAttribute('href', '/api/models/9/download');
  });
});
