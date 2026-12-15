import { render, screen, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { RunDetail } from '#lib/api/training.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

const route = vi.hoisted(() => ({ search: '?runs=1,2' }));
vi.mock('$app/state', () => ({
  page: {
    params: { id: '2' },
    get url() {
      return new URL(`http://localhost/experiments/2/compare${route.search}`);
    }
  }
}));

const trainingApi = vi.hoisted(() => ({ getRun: vi.fn() }));
vi.mock('#lib/api/training.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/training.js')>()),
  ...trainingApi
}));

function run(id: number, overrides: Partial<RunDetail> = {}): RunDetail {
  return {
    id,
    experiment_id: 2,
    dataset_id: 4,
    dataset_version: 1,
    status: 'succeeded',
    model_id: 'random_forest',
    task: 'classification',
    task_guessed: true,
    target: 'colour',
    features: ['price'],
    params: { n_estimators: 100 },
    test_size: 0.2,
    seed: 42,
    use_gpu: false,
    metrics: { accuracy: 0.9, log_loss: 0.3, train_score: 1 },
    data_info: {
      rows_used: 1000,
      features_used: ['price'],
      timings: { total: 2 }
    },
    model_info: { id: 'random_forest', params: { n_estimators: 100 }, device: 'cpu', bytes: 1 },
    created_at: '2026-12-09T10:00:00Z',
    report: null,
    ...overrides
  } as unknown as RunDetail;
}

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  route.search = '?runs=1,2';
});

describe('Compare page', () => {
  it('marks the best score of each row, using the smaller number for losses', async () => {
    trainingApi.getRun.mockImplementation((id: number) =>
      Promise.resolve(
        id === 1
          ? run(1, { metrics: { accuracy: 0.9, log_loss: 0.4, train_score: 1 } })
          : run(2, {
              model_id: 'xgboost',
              metrics: { accuracy: 0.95, log_loss: 0.2, train_score: 1 }
            })
      )
    );
    render(Page);

    const scores = await screen.findByRole('heading', { name: 'Scores' });
    const table = within(scores.closest('section') as HTMLElement);
    const accuracy = table.getByText('Accuracy').closest('tr') as HTMLElement;
    expect(within(accuracy).getByText('best').closest('td')).toHaveTextContent('0.95');
    const loss = table.getByText('Log loss').closest('tr') as HTMLElement;
    expect(within(loss).getByText('best').closest('td')).toHaveTextContent('0.2');
    expect(table.queryByText('train_score')).toBeNull();
  });

  it('marks the settings and parameters that differ', async () => {
    trainingApi.getRun.mockImplementation((id: number) =>
      Promise.resolve(
        id === 1
          ? run(1)
          : run(2, {
              seed: 7,
              params: { n_estimators: 300 },
              model_info: {
                id: 'random_forest',
                params: { n_estimators: 300 },
                device: 'cpu',
                gpu_fallback: false,
                bytes: 1,
                versions: {}
              }
            })
      )
    );
    render(Page);

    const seed = (await screen.findByText('Random seed')).closest('th') as HTMLElement;
    expect(within(seed).getByTitle('differs')).toBeInTheDocument();
    const rows = (await screen.findByText('Rows used')).closest('th') as HTMLElement;
    expect(within(rows).queryByTitle('differs')).toBeNull();
    const param = screen.getByText('n_estimators').closest('th') as HTMLElement;
    expect(within(param).getByTitle('differs')).toBeInTheDocument();
  });

  it('does not rank scores of different kinds of problems', async () => {
    trainingApi.getRun.mockImplementation((id: number) =>
      Promise.resolve(
        id === 1 ? run(1) : run(2, { task: 'regression', metrics: { r2: 0.9, train_score: 0.9 } })
      )
    );
    render(Page);

    expect(await screen.findByText(/solve different kinds of problems/)).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Scores' })).toBeNull();
  });

  it('compares image runs by score and picture settings without table columns', async () => {
    const image = (id: number, over: Partial<RunDetail>, best: number, images = 300) =>
      run(id, {
        task: 'image_classification',
        model_id: id === 1 ? 'resnet18' : 'mobilenet_v2',
        features: [],
        metrics: { accuracy: 0.8, f1_macro: 0.7, precision_macro: 0.7, train_score: 1 },
        data_info: {
          images_total: images,
          images_train: 200,
          images_val: 50,
          images_test: 50,
          classes: [],
          img_size: 224,
          epochs_run: 5,
          best_epoch: best
        } as unknown as RunDetail['data_info'],
        model_info: {
          id: 'x',
          params: { epochs: id === 1 ? 5 : 8 },
          device: 'cpu',
          gpu_fallback: false,
          bytes: 1,
          versions: {}
        },
        ...over
      });
    trainingApi.getRun.mockImplementation((id: number) =>
      Promise.resolve(
        id === 1
          ? image(1, {}, 3)
          : image(2, { metrics: { accuracy: 0.9, f1_macro: 0.8, train_score: 1 } }, 4)
      )
    );
    render(Page);

    const scores = await screen.findByRole('heading', { name: 'Scores' });
    const table = within(scores.closest('section') as HTMLElement);
    const accuracy = table.getByText('Accuracy').closest('tr') as HTMLElement;
    expect(within(accuracy).getByText('best').closest('td')).toHaveTextContent('0.9');
    expect(table.getByText('Precision (average)')).toBeInTheDocument();
    expect(screen.getAllByText('ResNet-18').length).toBeGreaterThan(0);
    expect(screen.getAllByText('MobileNetV2').length).toBeGreaterThan(0);
    expect(screen.getByText('Pictures used')).toBeInTheDocument();
    expect(screen.getByText('Best epoch')).toBeInTheDocument();
    expect(screen.queryByText('Columns used')).toBeNull();
    const param = screen.getByText('epochs').closest('th') as HTMLElement;
    expect(within(param).getByTitle('differs')).toBeInTheDocument();
    const model = screen.getByText('Model').closest('th') as HTMLElement;
    expect(within(model).getByTitle('differs')).toBeInTheDocument();
  });

  it('asks for at least two runs and fetches nothing otherwise', async () => {
    route.search = '?runs=1';
    render(Page);

    expect(await screen.findByText(/Choose at least two finished runs/)).toBeInTheDocument();
    expect(trainingApi.getRun).not.toHaveBeenCalled();
  });
});
