import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Run } from '#lib/api/training.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '2' }, url: new URL('http://localhost/experiments/2') }
}));

const trainingApi = vi.hoisted(() => ({ getExperiment: vi.fn(), listRuns: vi.fn() }));
vi.mock('#lib/api/training.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/training.js')>()),
  ...trainingApi
}));

const run = (id: number, overrides: Partial<Run> = {}) =>
  ({
    id,
    experiment_id: 2,
    dataset_id: 4,
    status: 'succeeded',
    model_id: 'random_forest',
    task: 'classification',
    metrics: { accuracy: 0.9123 },
    data_info: { rows_used: 1000 },
    created_at: '2026-12-09T10:00:00Z',
    ...overrides
  }) as Run;

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  trainingApi.getExperiment.mockResolvedValue({
    id: 2,
    name: 'shop: colour',
    dataset_id: 4,
    target: 'colour',
    created_by: null,
    created_at: '2026-12-09T10:00:00Z',
    run_count: 2
  });
});

describe('Experiment page', () => {
  it('lists the runs with their headline score', async () => {
    trainingApi.listRuns.mockResolvedValue({
      total: 2,
      items: [run(9), run(8, { model_id: 'xgboost', status: 'failed', metrics: null })]
    });
    render(Page);

    expect(await screen.findByRole('heading', { name: 'shop: colour' })).toBeInTheDocument();
    expect(screen.getByText('accuracy 0.9123')).toBeInTheDocument();
    expect(within(screen.getByRole('table')).getByText('XGBoost')).toBeInTheDocument();
    expect(trainingApi.listRuns).toHaveBeenCalledWith(
      2,
      50,
      expect.objectContaining({ sort: 'created', desc: true })
    );
  });

  it('asks the server for the best first, with the smaller number first for errors', async () => {
    trainingApi.listRuns.mockResolvedValue({ total: 1, items: [run(9)] });
    render(Page);
    await screen.findByRole('heading', { name: 'shop: colour' });

    await fireEvent.change(screen.getByRole('combobox', { name: 'Show first' }), {
      target: { value: 'rmse' }
    });

    await waitFor(() =>
      expect(trainingApi.listRuns).toHaveBeenLastCalledWith(
        2,
        50,
        expect.objectContaining({ sort: 'rmse', desc: false })
      )
    );
    await fireEvent.change(screen.getByRole('combobox', { name: 'Status' }), {
      target: { value: 'failed' }
    });
    await waitFor(() =>
      expect(trainingApi.listRuns).toHaveBeenLastCalledWith(
        2,
        50,
        expect.objectContaining({ status: 'failed' })
      )
    );
  });

  it('links to the comparison once two finished runs are ticked, and not before', async () => {
    trainingApi.listRuns.mockResolvedValue({
      total: 3,
      items: [run(9), run(8), run(7, { status: 'failed', metrics: null })]
    });
    render(Page);
    await screen.findByRole('heading', { name: 'shop: colour' });

    expect(screen.getByText('Tick 2 to 4 finished runs to compare them.')).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: /RUN-007/ })).toBeDisabled();
    await fireEvent.click(screen.getByRole('checkbox', { name: /RUN-009/ }));
    expect(screen.queryByRole('link', { name: /Compare/ })).toBeNull();
    await fireEvent.click(screen.getByRole('checkbox', { name: /RUN-008/ }));

    const link = screen.getByRole('link', { name: 'Compare 2 runs' });
    expect(link).toHaveAttribute('href', expect.stringMatching(/\/compare\?runs=8%2C9$/));
  });

  it('says so when there are no runs', async () => {
    trainingApi.listRuns.mockResolvedValue({ total: 0, items: [] });
    render(Page);

    expect(await screen.findByText('This experiment has no runs.')).toBeInTheDocument();
  });
});
