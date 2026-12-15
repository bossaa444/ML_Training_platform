import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { User } from '#lib/api/auth.js';
import type { Dataset } from '#lib/api/datasets.js';
import type { Job } from '#lib/api/jobs.js';
import { auth } from '#lib/auth.svelte.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { MAX_PREDICT_IMAGE_BYTES } from '#lib/images.js';
import { projects } from '#lib/projects.svelte.js';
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

const servingApi = vi.hoisted(() => ({
  getModel: vi.fn(),
  predictImage: vi.fn(),
  startImagePrediction: vi.fn(),
  startBatchPredict: vi.fn()
}));
vi.mock('#lib/api/serving.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/serving.js')>()),
  ...servingApi
}));

const NOW = '2026-12-09T10:00:00Z';

function signIn(role: 'viewer' | 'editor') {
  auth.phase = 'in';
  auth.user = { id: 4, username: 'sam', role: 'member' } as User;
  projects.list = [{ id: 1, name: 'A', role, created_at: NOW }];
  projects.current = 1;
}

const dataset = (
  id: number,
  name: string,
  kind: 'table' | 'image',
  status: 'ready' | 'processing' = 'ready'
): Dataset =>
  ({
    id,
    name,
    kind,
    latest: { version: 3, status, rows: 120, columns: null }
  }) as unknown as Dataset;

const picture = (name = 'cat.png', type = 'image/png') =>
  new File([new Uint8Array(64)], name, { type });

function chooseFile(file: File) {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
  return fireEvent.change(input, { target: { files: [file] } });
}

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  signIn('editor');
  URL.createObjectURL = vi.fn(() => 'blob:preview-1');
  URL.revokeObjectURL = vi.fn();
  servingApi.getModel.mockResolvedValue({
    run_id: 9,
    kind: 'image',
    model_id: 'resnet18',
    task: 'classification',
    target: 'label',
    features: [],
    classes: ['cat', 'dog', 'bird', 'fish'],
    bytes: 4096,
    sha256: 'x'.repeat(64),
    img_size: 224
  });
  datasetsApi.listDatasets.mockResolvedValue({
    total: 3,
    items: [
      dataset(1, 'pets', 'image'),
      dataset(2, 'prices', 'table'),
      dataset(3, 'half-done', 'image', 'processing')
    ]
  });
  jobsApi.followJob.mockReturnValue(() => {});
  jobsApi.cancelJob.mockResolvedValue(undefined);
});

describe('Predict page for a picture model', () => {
  it('shows the drop zone and the model facts, not the JSON rows form', async () => {
    render(Page);

    expect(await screen.findByText('Drop a picture here, or choose a file')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Choose a picture' })).toBeInTheDocument();
    expect(document.querySelector('input[type="file"]')).toHaveAttribute(
      'accept',
      expect.stringContaining('.png')
    );
    expect(screen.getByText(/4 classes · pictures are resized to 224×224 px/)).toBeInTheDocument();
    expect(screen.queryByText('Columns the table must contain')).not.toBeInTheDocument();
    expect(screen.queryByText(/send them as JSON/)).not.toBeInTheDocument();
  });

  it('classifies a chosen picture and shows sorted bars with percentages', async () => {
    servingApi.predictImage.mockResolvedValue({
      top: [
        { label: 'dog', probability: 0.2 },
        { label: 'cat', probability: 0.7 },
        { label: 'bird', probability: 0.1 }
      ],
      classes: 4,
      model: { run_id: 9, model_id: 'resnet18' }
    });
    render(Page);
    await screen.findByText('Drop a picture here, or choose a file');
    const file = picture();

    await chooseFile(file);

    await waitFor(() =>
      expect(servingApi.predictImage).toHaveBeenCalledWith(9, file, 3, expect.any(AbortSignal))
    );
    const table = await screen.findByRole('table', { name: 'Most likely classes' });
    const rows = within(table).getAllByRole('row').slice(1);
    expect(rows.map((r) => r.textContent)).toEqual(['cat70.0%', 'dog20.0%', 'bird10.0%']);
    expect(screen.getByAltText('The chosen picture')).toHaveAttribute('src', 'blob:preview-1');
  });

  it('asks for the chosen number of classes, up to the number the model has', async () => {
    servingApi.predictImage.mockResolvedValue({
      top: [{ label: 'cat', probability: 1 }],
      classes: 4,
      model: { run_id: 9, model_id: 'resnet18' }
    });
    render(Page);
    await screen.findByText('Drop a picture here, or choose a file');
    await chooseFile(picture());
    await screen.findByRole('table', { name: 'Most likely classes' });

    const select = screen.getByLabelText('Classes to show');
    expect(within(select).getAllByRole('option')).toHaveLength(4);
    await fireEvent.change(select, { target: { value: '4' } });

    await waitFor(() =>
      expect(servingApi.predictImage).toHaveBeenLastCalledWith(
        9,
        expect.anything(),
        4,
        expect.any(AbortSignal)
      )
    );
  });

  it('refuses a file that is too large without a request', async () => {
    render(Page);
    await screen.findByText('Drop a picture here, or choose a file');

    await chooseFile(
      new File([new Uint8Array(MAX_PREDICT_IMAGE_BYTES + 1)], 'big.png', { type: 'image/png' })
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('The limit is 10 MB');
    expect(servingApi.predictImage).not.toHaveBeenCalled();
  });

  it('refuses a file that is not a picture without a request', async () => {
    render(Page);
    await screen.findByText('Drop a picture here, or choose a file');

    await chooseFile(new File(['hello'], 'notes.txt', { type: 'text/plain' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('not a supported picture');
    expect(servingApi.predictImage).not.toHaveBeenCalled();
  });

  it('shows an API error in the user language', async () => {
    servingApi.predictImage.mockRejectedValue(new ApiError(422, 'image.unreadable', {}));
    render(Page);
    await screen.findByText('Drop a picture here, or choose a file');

    await chooseFile(picture());

    expect(await screen.findByRole('alert')).toHaveTextContent('This picture cannot be read.');
  });

  it('lets a viewer classify one picture but offers no batch', async () => {
    signIn('viewer');
    servingApi.predictImage.mockResolvedValue({
      top: [{ label: 'cat', probability: 0.9 }],
      classes: 4,
      model: { run_id: 9, model_id: 'resnet18' }
    });
    render(Page);
    await screen.findByText('Drop a picture here, or choose a file');

    await chooseFile(picture());

    await screen.findByRole('table', { name: 'Most likely classes' });
    expect(screen.queryByText('Classify a whole picture dataset')).not.toBeInTheDocument();
    expect(datasetsApi.listDatasets).not.toHaveBeenCalled();
  });

  it('lets an editor classify a whole dataset and download the result', async () => {
    servingApi.startImagePrediction.mockResolvedValue({ job_id: 41, dataset_id: 1, version: 3 });
    let push: (job: Job) => void = () => {};
    jobsApi.followJob.mockImplementation((_id: number, onJob: (job: Job) => void) => {
      push = onJob;
      return () => {};
    });
    render(Page);
    await screen.findByText('Classify a whole picture dataset');

    const choices = await screen.findByLabelText('Picture dataset');
    expect(
      within(choices)
        .getAllByRole('option')
        .map((o) => o.textContent?.trim())
    ).toEqual(['Choose a picture dataset', 'pets · 120']);
    expect(screen.getByRole('button', { name: 'Start classifying' })).toBeDisabled();
    expect(screen.getByText(/probability_<class>/)).toBeInTheDocument();

    await fireEvent.change(choices, { target: { value: '1' } });
    await fireEvent.click(screen.getByLabelText(/Parquet/));
    await fireEvent.click(screen.getByRole('button', { name: 'Start classifying' }));

    await waitFor(() =>
      expect(servingApi.startImagePrediction).toHaveBeenCalledWith(9, {
        dataset_id: 1,
        version: 3,
        format: 'parquet'
      })
    );
    expect(datasetsApi.listDatasets).toHaveBeenCalledWith(200, 0, 1);
    await waitFor(() => expect(jobsApi.followJob).toHaveBeenCalled());
    push({ id: 41, status: 'running', progress: 0.5, stage: 'predict' } as Job);
    expect(
      await screen.findByText('Classifying the pictures…', { selector: 'h2' })
    ).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(jobsApi.cancelJob).toHaveBeenCalledWith(41);

    push({ id: 41, status: 'succeeded', progress: 1, result: { rows: 120 } } as unknown as Job);
    expect(await screen.findByText('Done: 120 pictures classified.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Download the result' })).toHaveAttribute(
      'href',
      '/api/predictions/41/download'
    );
  });
});
