import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { DatasetDetail, Version } from '#lib/api/datasets.js';
import type { ModelInfo } from '#lib/api/training.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '4' }, url: new URL('http://localhost/datasets/4/train?v=1') }
}));
const navigation = vi.hoisted(() => ({ goto: vi.fn() }));
vi.mock('$app/navigation', () => navigation);

const datasetsApi = vi.hoisted(() => ({ getDataset: vi.fn() }));
vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...datasetsApi
}));

const trainingApi = vi.hoisted(() => ({
  listModels: vi.fn(),
  getTrainingSystem: vi.fn(),
  recommendModels: vi.fn(),
  suggestTask: vi.fn(),
  createRun: vi.fn()
}));
vi.mock('#lib/api/training.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/training.js')>()),
  ...trainingApi
}));

const COLUMNS = [
  { name: 'id', type: 'BIGINT' },
  { name: 'colour', type: 'VARCHAR' },
  { name: 'price', type: 'DOUBLE' }
];

const version = (overrides: Partial<Version> = {}) =>
  ({
    id: 1,
    dataset_id: 4,
    version: 1,
    status: 'ready',
    original_filename: 'shop.csv',
    rows: 5000,
    columns: COLUMNS,
    size_bytes: 2048,
    warnings: [],
    job: null,
    ...overrides
  }) as Version;

const detail = (v: Version = version()): DatasetDetail => ({
  id: 4,
  name: 'shop',
  created_by: null,
  created_at: '2026-12-09T10:00:00Z',
  versions: [v]
});

const model = (id: string, extra: Partial<ModelInfo> = {}): ModelInfo => ({
  id,
  tasks: ['classification', 'regression'],
  complexity: 2,
  gpu: false,
  note: '',
  params: {
    classification: [
      {
        name: 'n_estimators',
        kind: 'int',
        default: 100,
        min: 1,
        max: 1000,
        choices: [],
        min_items: null,
        max_items: null
      }
    ]
  },
  defaults: { classification: { n_estimators: 100 }, regression: {} },
  ...extra
});

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  datasetsApi.getDataset.mockResolvedValue(detail());
  trainingApi.listModels.mockResolvedValue([model('random_forest'), model('svm')]);
  trainingApi.getTrainingSystem.mockResolvedValue({
    gpus: [],
    gpu_mode: 'auto',
    cpu_count: 4,
    memory_budget_mb: 2048,
    libraries: {}
  });
  trainingApi.recommendModels.mockResolvedValue({
    models: ['random_forest'],
    data_size: 'medium'
  });
  trainingApi.suggestTask.mockResolvedValue({
    task: 'classification',
    reason: 'text_or_boolean',
    distinct: 3,
    rows: 5000,
    column_type: 'VARCHAR'
  });
  trainingApi.createRun.mockResolvedValue({
    run_id: 9,
    experiment_id: 2,
    job_id: 31,
    task: 'classification',
    task_guessed: true
  });
});

const chooseTarget = async (name: string) => {
  const select = await screen.findByRole('combobox', { name: 'What do you want to predict?' });
  await fireEvent.change(select, { target: { value: name } });
};

describe('Train page', () => {
  it('cannot start before a target is chosen', async () => {
    render(Page);

    expect(await screen.findByRole('heading', { name: 'Train a model' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Start training' })).toBeDisabled();
  });

  it('guesses the kind of problem, recommends a model, and starts the run', async () => {
    render(Page);
    await chooseTarget('colour');

    await waitFor(() => expect(trainingApi.suggestTask).toHaveBeenCalledWith(4, 'colour', 1));
    expect(await screen.findByText(/Guessed from the data: Pick a category/)).toBeInTheDocument();
    expect(await screen.findByText('Recommended')).toBeInTheDocument();

    const start = screen.getByRole('button', { name: 'Start training' });
    await waitFor(() => expect(start).toBeEnabled());
    await fireEvent.click(start);

    await waitFor(() => expect(trainingApi.createRun).toHaveBeenCalledTimes(1));
    expect(trainingApi.createRun).toHaveBeenCalledWith({
      dataset_id: 4,
      version: 1,
      target: 'colour',
      model: 'random_forest',
      task: 'classification',
      features: undefined,
      params: {},
      test_size: 0.2,
      seed: 42,
      use_gpu: false
    });
    await waitFor(() =>
      expect(navigation.goto).toHaveBeenCalledWith(
        expect.stringMatching(/\/experiments\/2\/runs\/9$/)
      )
    );
  });

  it('shows why a run could not be started', async () => {
    trainingApi.createRun.mockRejectedValue(new ApiError(422, 'training.target_single_class', {}));
    render(Page);
    await chooseTarget('colour');
    const start = screen.getByRole('button', { name: 'Start training' });
    await waitFor(() => expect(start).toBeEnabled());
    await fireEvent.click(start);

    expect(await screen.findByRole('alert')).toHaveTextContent(/only one value/);
    expect(navigation.goto).not.toHaveBeenCalled();
  });

  it('refuses a dataset that is not ready', async () => {
    datasetsApi.getDataset.mockResolvedValue(detail(version({ status: 'processing' })));
    render(Page);

    expect(await screen.findByRole('alert')).toHaveTextContent('not ready');
    expect(screen.queryByRole('button', { name: 'Start training' })).toBeNull();
  });
});
