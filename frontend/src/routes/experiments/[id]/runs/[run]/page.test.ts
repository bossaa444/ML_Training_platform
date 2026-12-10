import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Job } from '#lib/api/jobs.js';
import type { RunDetail } from '#lib/api/training.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '2', run: '9' }, url: new URL('http://localhost/experiments/2/runs/9') }
}));

const datasetsApi = vi.hoisted(() => ({ getDataset: vi.fn() }));
vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...datasetsApi
}));

const jobsApi = vi.hoisted(() => ({ followJob: vi.fn(), cancelJob: vi.fn() }));
vi.mock('#lib/api/jobs.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/jobs.js')>()),
  ...jobsApi
}));

const navigation = vi.hoisted(() => ({ goto: vi.fn() }));
vi.mock('$app/navigation', () => navigation);

const trainingApi = vi.hoisted(() => ({ getRun: vi.fn(), deleteRun: vi.fn() }));
vi.mock('#lib/api/training.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/training.js')>()),
  ...trainingApi
}));

function run(overrides: Partial<RunDetail> = {}): RunDetail {
  return {
    id: 9,
    experiment_id: 2,
    dataset_id: 4,
    dataset_version: 1,
    status: 'succeeded',
    model_id: 'random_forest',
    task: 'classification',
    task_guessed: true,
    target: 'colour',
    features: ['price'],
    params: {},
    test_size: 0.2,
    seed: 42,
    use_gpu: false,
    metrics: { accuracy: 0.9, balanced_accuracy: 0.88, train_score: 0.99 },
    data_info: {
      rows_total: 1000,
      rows_usable: 1000,
      rows_without_target: 0,
      rows_used: 1000,
      rows_train: 800,
      rows_test: 200,
      sampled: false,
      sample_fraction: null,
      sample_method: null,
      stratified_split: true,
      classes: ['a', 'b'],
      features_used: ['price'],
      features_dropped: [{ name: 'id', reason: 'id_like' }],
      timings: { total: 1.5, fit: 1 }
    },
    model_info: {
      id: 'random_forest',
      params: {},
      device: 'cpu',
      gpu_fallback: true,
      bytes: 2048,
      versions: {}
    },
    error_code: null,
    error_params: {},
    error_detail: null,
    created_at: '2026-12-09T10:00:00Z',
    started_at: '2026-12-09T10:00:01Z',
    finished_at: '2026-12-09T10:00:03Z',
    job: { id: 31, status: 'succeeded', progress: 1, stage: 'save' },
    report: {
      confusion_matrix: {
        labels: ['a', 'b'],
        matrix: [
          [90, 10],
          [5, 95]
        ]
      },
      per_class: [{ label: 'a', precision: 0.9, recall: 0.9, f1: 0.9, support: 100 }],
      roc: { curves: [{ label: 'a', fpr: [0, 1], tpr: [0, 1], auc: 0.9 }] },
      importance: { method: 'permutation', items: [{ feature: 'price', importance: 0.4 }] }
    },
    ...overrides
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  datasetsApi.getDataset.mockResolvedValue({ id: 4, name: 'shop', versions: [] });
  jobsApi.followJob.mockReturnValue(() => {});
});

describe('Run page', () => {
  it('shows the results of a finished run', async () => {
    trainingApi.getRun.mockResolvedValue(run());
    render(Page);

    expect(await screen.findByRole('heading', { name: 'Random Forest' })).toBeInTheDocument();
    expect(screen.getByText('Accuracy')).toBeInTheDocument();
    expect(screen.getByText('Accuracy').closest('li')).toHaveTextContent('0.9');
    expect(screen.getByRole('table', { name: 'Confusion matrix' })).toBeInTheDocument();
    expect(screen.getByText('What mattered most')).toBeInTheDocument();
    expect(screen.getByText(/looks like an ID/)).toBeInTheDocument();
    expect(screen.getByText(/GPU could not be used/)).toBeInTheDocument();
    expect(jobsApi.followJob).not.toHaveBeenCalled();
  });

  it('warns when the score on the learning rows is far above the checking rows', async () => {
    trainingApi.getRun.mockResolvedValue(run({ metrics: { accuracy: 0.7, train_score: 0.99 } }));
    render(Page);

    expect(await screen.findByText(/may have memorised the data/)).toBeInTheDocument();
  });

  it('follows a running job, shows its log, and reloads when it ends', async () => {
    let end: () => void = () => {};
    let push: (job: Job) => void = () => {};
    jobsApi.followJob.mockImplementation(
      (_id: number, onJob: (j: Job) => void, onEnd: () => void) => {
        push = onJob;
        end = onEnd;
        return () => {};
      }
    );
    trainingApi.getRun.mockResolvedValueOnce(
      run({
        status: 'running',
        metrics: null,
        report: null,
        data_info: null,
        model_info: null,
        job: { id: 31, status: 'running', progress: 0.3, stage: 'fit' }
      })
    );
    render(Page);

    expect(await screen.findByText('Training in progress')).toBeInTheDocument();
    await waitFor(() =>
      expect(jobsApi.followJob).toHaveBeenCalledWith(31, expect.any(Function), expect.any(Function))
    );
    push({
      id: 31,
      status: 'running',
      progress: 0.5,
      stage: 'fit',
      log: 'training random_forest'
    } as Job);
    expect(await screen.findByText('training random_forest')).toBeInTheDocument();

    trainingApi.getRun.mockResolvedValue(run());
    end();
    expect(await screen.findByText('Results')).toBeInTheDocument();
  });

  it('cancels a running run', async () => {
    trainingApi.getRun.mockResolvedValue(
      run({
        status: 'running',
        metrics: null,
        report: null,
        job: { id: 31, status: 'running', progress: 0.3, stage: 'fit' }
      })
    );
    jobsApi.cancelJob.mockResolvedValue({});
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));

    expect(jobsApi.cancelJob).toHaveBeenCalledWith(31);
  });

  it('explains a failed run in the user language', async () => {
    trainingApi.getRun.mockResolvedValue(
      run({
        status: 'failed',
        metrics: null,
        report: null,
        error_code: 'training.too_few_rows',
        error_params: { rows: 3, min: 20 }
      })
    );
    render(Page);

    expect(await screen.findByText('This run did not finish.')).toBeInTheDocument();
    expect(screen.getByText(/Only 3 rows have a value in the target/)).toBeInTheDocument();
  });

  it('deletes a finished run after a confirmation and leaves for the experiment', async () => {
    trainingApi.getRun.mockResolvedValue(run());
    trainingApi.deleteRun.mockResolvedValue(undefined);
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Delete this run' }));
    expect(trainingApi.deleteRun).not.toHaveBeenCalled();
    await fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));

    await waitFor(() => expect(trainingApi.deleteRun).toHaveBeenCalledWith(9));
    await waitFor(() =>
      expect(navigation.goto).toHaveBeenCalledWith(expect.stringMatching(/\/experiments\/2$/))
    );
  });

  it('says so when a run was cancelled', async () => {
    trainingApi.getRun.mockResolvedValue(run({ status: 'cancelled', metrics: null, report: null }));
    render(Page);

    expect(await screen.findByText('This run was cancelled.')).toBeInTheDocument();
  });
});
