import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { DatasetDetail, Version } from '#lib/api/datasets.js';
import type { ModelInfo, ParamSpec, TrainingSystem } from '#lib/api/training.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '7' }, url: new URL('http://localhost/datasets/7/train?v=1') }
}));
const navigation = vi.hoisted(() => ({ goto: vi.fn() }));
vi.mock('$app/navigation', () => navigation);

const perms = vi.hoisted(() => ({ edit: true }));
vi.mock('#lib/permissions.svelte.js', () => ({
  canEdit: () => perms.edit,
  canManage: () => perms.edit
}));

const datasetsApi = vi.hoisted(() => ({ getDataset: vi.fn(), getImageProfile: vi.fn() }));
vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...datasetsApi
}));

const trainingApi = vi.hoisted(() => ({
  listModels: vi.fn(),
  getTrainingSystem: vi.fn(),
  recommendModels: vi.fn(),
  suggestTask: vi.fn(),
  createRun: vi.fn(),
  createImageRun: vi.fn()
}));
vi.mock('#lib/api/training.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/training.js')>()),
  ...trainingApi
}));

const spec = (name: string, extra: Partial<ParamSpec>): ParamSpec => ({
  name,
  kind: 'int',
  default: null,
  min: null,
  max: null,
  choices: [],
  min_items: null,
  max_items: null,
  ...extra
});

const model = (id: string, complexity = 2): ModelInfo => ({
  id,
  tasks: ['image_classification'],
  complexity,
  gpu: true,
  note: '',
  params: {
    image_classification: [
      spec('img_size', { default: 224, min: 32, max: 512 }),
      spec('batch_size', { default: 32, min: 1, max: 256 }),
      spec('epochs', { default: 10, min: 1, max: 100 }),
      spec('learning_rate', { kind: 'float', default: 0.001, min: 0.00001, max: 1 }),
      spec('mode', { kind: 'choice', default: 'head_only', choices: ['head_only', 'fine_tune'] }),
      spec('pretrained', { kind: 'bool', default: true }),
      spec('augment', { kind: 'bool', default: true }),
      spec('patience', { default: 3, min: 1, max: 50 })
    ]
  },
  defaults: {
    image_classification: {
      img_size: 224,
      batch_size: 32,
      epochs: 10,
      learning_rate: 0.001,
      mode: 'head_only',
      pretrained: true,
      augment: true,
      patience: 3
    }
  }
});

const version = {
  id: 1,
  dataset_id: 7,
  version: 1,
  status: 'ready',
  original_filename: 'cats.zip',
  rows: 120,
  columns: [],
  warnings: [],
  job: null
} as unknown as Version;

const detail: DatasetDetail = {
  id: 7,
  name: 'cats',
  kind: 'image',
  created_by: null,
  created_at: '2026-12-09T10:00:00Z',
  versions: [version]
};

const system = (extra: Partial<TrainingSystem> = {}): TrainingSystem => ({
  gpus: [],
  gpu_mode: 'auto',
  cpu_count: 4,
  memory_budget_mb: 2048,
  libraries: {},
  torch: { version: '2.4.0' },
  torchvision: '0.19.0',
  ...extra
});

const profile = (labeled: boolean) => ({
  status: 'ready',
  progress: 1,
  profile: { kind: 'image', images: 120, labeled, classes: [] }
});

beforeEach(() => {
  vi.resetAllMocks();
  perms.edit = true;
  setLocale('en');
  datasetsApi.getDataset.mockResolvedValue(detail);
  datasetsApi.getImageProfile.mockResolvedValue(profile(true));
  trainingApi.listModels.mockResolvedValue([model('resnet18'), model('custom_cnn', 1)]);
  trainingApi.getTrainingSystem.mockResolvedValue(system());
  trainingApi.createImageRun.mockResolvedValue({
    run_id: 9,
    experiment_id: 2,
    job_id: 31,
    task: 'image_classification',
    task_guessed: false
  });
});

const field = (name: string) =>
  screen.getByLabelText(new RegExp('^' + name.replace(/[()]/g, '\\$&')));

const start = () => screen.findByRole('button', { name: 'Start training' });

const ready = async () => {
  const button = await start();
  await screen.findByText('A medium network that trains steadily. A good default.');
  await waitFor(() => expect(field('Epochs')).toHaveValue(10));
  return button;
};

describe('Image train page', () => {
  it('shows image models and parameters, without a target picker', async () => {
    render(Page);
    await ready();

    expect(trainingApi.listModels).toHaveBeenCalledWith('image_classification');
    expect(screen.getByRole('heading', { name: 'Train a picture classifier' })).toBeInTheDocument();
    expect(screen.getByText('ResNet-18')).toBeInTheDocument();
    expect(screen.getByText('Custom CNN')).toBeInTheDocument();
    expect(field('Picture size (pixels)')).toHaveValue(224);
    expect(field('Batch size')).toHaveValue(32);
    expect(field('Learning rate')).toHaveValue(0.001);
    expect(field('Stop after this many epochs without improvement')).toHaveValue(3);
    expect(screen.getByRole('option', { name: 'Last layer only' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Fine-tune the whole model' })).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'What do you want to predict?' })).toBeNull();
    expect(screen.queryByText('Columns the model may use')).toBeNull();
  });

  it('starts a run on automatic device without use_gpu, then opens the run', async () => {
    render(Page);
    await fireEvent.click(await ready());

    await waitFor(() => expect(trainingApi.createImageRun).toHaveBeenCalledTimes(1));
    const body = trainingApi.createImageRun.mock.calls[0][0];
    expect(body).toEqual({
      dataset_id: 7,
      version: 1,
      model: 'resnet18',
      params: {},
      test_size: 0.2,
      seed: 42
    });
    expect(body).not.toHaveProperty('use_gpu');
    expect(trainingApi.createRun).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(navigation.goto).toHaveBeenCalledWith(
        expect.stringMatching(/\/experiments\/2\/runs\/9$/)
      )
    );
  });

  it('maps the device choice to use_gpu and sends changed parameters', async () => {
    trainingApi.getTrainingSystem.mockResolvedValue(
      system({ gpus: [{ name: 'RTX 4070', memory_mb: 12000, driver: '555' }] })
    );
    render(Page);
    const button = await ready();
    expect(await screen.findByText('GPU found: RTX 4070')).toBeInTheDocument();

    await fireEvent.change(field('Device'), { target: { value: 'gpu' } });
    await fireEvent.input(field('Epochs'), { target: { value: '5' } });
    await fireEvent.click(field('Augment pictures'));
    await fireEvent.change(field('Training mode'), {
      target: { value: 'fine_tune' }
    });
    await fireEvent.click(button);

    await waitFor(() => expect(trainingApi.createImageRun).toHaveBeenCalledTimes(1));
    expect(trainingApi.createImageRun.mock.calls[0][0]).toMatchObject({
      use_gpu: true,
      params: { epochs: 5, augment: false, mode: 'fine_tune' }
    });
  });

  it('sends use_gpu false for CPU and warns that it is slow', async () => {
    render(Page);
    const button = await ready();
    expect(screen.getByText(/training on the CPU is much slower/)).toBeInTheDocument();
    expect(screen.getByText('No GPU was found on the server.')).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'GPU' })).toBeDisabled();

    await fireEvent.change(field('Device'), { target: { value: 'cpu' } });
    await fireEvent.click(button);

    await waitFor(() => expect(trainingApi.createImageRun).toHaveBeenCalledTimes(1));
    expect(trainingApi.createImageRun.mock.calls[0][0]).toMatchObject({ use_gpu: false });
  });

  it('renders a bool parameter as a checkbox', async () => {
    render(Page);
    await ready();

    const box = field('Start from pretrained weights');
    expect(box).toHaveAttribute('type', 'checkbox');
    expect(box).toBeChecked();
    await fireEvent.click(box);
    expect(box).not.toBeChecked();
  });

  it('blocks a value outside the allowed range', async () => {
    render(Page);
    const button = await ready();

    await fireEvent.input(field('Epochs'), { target: { value: '500' } });

    expect(await screen.findByText(/"Epochs" between 1 and 100/)).toBeInTheDocument();
    expect(button).toBeDisabled();

    await fireEvent.input(field('Epochs'), { target: { value: '12' } });
    await waitFor(() => expect(button).toBeEnabled());
  });

  it('disables training when PyTorch is not installed', async () => {
    trainingApi.getTrainingSystem.mockResolvedValue(system({ torch: null, torchvision: null }));
    render(Page);

    expect(
      await screen.findByText(/PyTorch is not installed on the server, so/)
    ).toBeInTheDocument();
    expect(await start()).toBeDisabled();
  });

  it('shows the command when the pretrained weights are missing, and copies it', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    trainingApi.createImageRun.mockRejectedValue(
      new ApiError(409, 'training.pretrained_missing', {
        model: 'resnet18',
        command: 'python -m mltp.vision.fetch resnet18'
      })
    );
    render(Page);
    await fireEvent.click(await ready());

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(/pretrained weights for ResNet-18 are not on the server/);
    const code = screen.getByText('python -m mltp.vision.fetch resnet18');
    expect(code.tagName).toBe('CODE');
    expect(navigation.goto).not.toHaveBeenCalled();

    await fireEvent.click(screen.getByRole('button', { name: 'Copy' }));
    expect(writeText).toHaveBeenCalledWith('python -m mltp.vision.fetch resnet18');
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument();
  });

  it('shows other training errors through the shared helper', async () => {
    trainingApi.createImageRun.mockRejectedValue(new ApiError(409, 'training.library_missing', {}));
    render(Page);
    await fireEvent.click(await ready());

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PyTorch is not installed on the server.'
    );
  });

  it('refuses an unlabeled dataset and links back', async () => {
    datasetsApi.getImageProfile.mockResolvedValue(profile(false));
    render(Page);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Training needs labels. This dataset can only be used for prediction.'
    );
    expect(screen.queryByRole('button', { name: 'Start training' })).toBeNull();
    expect(screen.getAllByRole('link', { name: /Back/ }).length).toBeGreaterThan(0);
  });

  it('is read-only for a viewer', async () => {
    perms.edit = false;
    render(Page);

    expect(await screen.findByText(/view-only access/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Start training' })).toBeNull();
    expect(trainingApi.listModels).not.toHaveBeenCalledWith('image_classification');
  });
});
