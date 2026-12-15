import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Dataset, Version } from '#lib/api/datasets.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { projects } from '#lib/projects.svelte.js';
import Page from './+page.svelte';

const api = vi.hoisted(() => ({
  listDatasets: vi.fn(),
  uploadCsv: vi.fn(),
  uploadImagesZip: vi.fn(),
  importImageFolder: vi.fn(),
  listImageFolders: vi.fn()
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
    original_filename: 'photos.zip',
    source_bytes: 1000,
    encoding: null,
    rows: 40,
    columns: null,
    size_bytes: 2048,
    types_inferred: null,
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

const zip = (name: string, size = 100) =>
  new File([new Uint8Array(size)], name, { type: 'application/zip' });

async function openChoice(label: string) {
  await screen.findByText('No datasets yet');
  await fireEvent.click(screen.getByRole('button', { name: /Import data/ }));
  await fireEvent.click(screen.getByRole('button', { name: label }));
}

const zipInput = (container: HTMLElement) =>
  container.querySelector('input[accept*=".zip"]') as HTMLInputElement;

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
  api.listDatasets.mockResolvedValue({ items: [], total: 0 });
  setLocale('en');
});

describe('Import menu', () => {
  it('offers a table, a zip of pictures and a server folder', async () => {
    render(Page);
    await screen.findByText('No datasets yet');
    await fireEvent.click(screen.getByRole('button', { name: /Import data/ }));

    expect(screen.getByRole('button', { name: 'A table (CSV file)' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pictures (a zip file)' })).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Pictures from a folder on the server' })
    ).toBeInTheDocument();
  });

  it('describes the class_name/picture.jpg layout and the prediction-only case', async () => {
    render(Page);
    await openChoice('Pictures (a zip file)');

    expect(screen.getByText(/class_name\/picture\.jpg/)).toBeInTheDocument();
    expect(screen.getByText(/prediction only/)).toBeInTheDocument();
  });
});

describe('Import pictures from a zip', () => {
  it('uploads the chosen zip with the project, file and default name', async () => {
    api.uploadImagesZip.mockResolvedValue({ dataset_id: 5, version_id: 5, job_id: 9 });
    const { container } = render(Page);
    await openChoice('Pictures (a zip file)');

    const file = zip('flowers.zip');
    await fireEvent.change(zipInput(container), { target: { files: [file] } });
    expect(await screen.findByDisplayValue('flowers')).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('button', { name: 'Import' }));

    await waitFor(() => expect(api.uploadImagesZip).toHaveBeenCalledTimes(1));
    const [sent, options] = api.uploadImagesZip.mock.calls[0];
    expect(sent).toBe(file);
    expect(options.projectId).toBe(1);
    expect(options.name).toBe('flowers');
    expect(await screen.findByText(/The import has started/)).toBeInTheDocument();
    await waitFor(() => expect(api.listDatasets.mock.calls.length).toBeGreaterThan(1));
  });

  it('uses the name the user typed', async () => {
    api.uploadImagesZip.mockResolvedValue({ dataset_id: 5, version_id: 5, job_id: 9 });
    const { container } = render(Page);
    await openChoice('Pictures (a zip file)');

    await fireEvent.change(zipInput(container), { target: { files: [zip('flowers.zip')] } });
    const field = await screen.findByDisplayValue('flowers');
    await fireEvent.input(field, { target: { value: 'My flowers' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Import' }));

    await waitFor(() => expect(api.uploadImagesZip).toHaveBeenCalled());
    expect(api.uploadImagesZip.mock.calls[0][1].name).toBe('My flowers');
  });

  it('refuses a file that is not a zip, without sending it', async () => {
    const { container } = render(Page);
    await openChoice('Pictures (a zip file)');

    await fireEvent.change(zipInput(container), {
      target: { files: [new File(['x'], 'notes.csv')] }
    });

    expect(await screen.findByText('Only .zip files can be uploaded here.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Import' })).toBeDisabled();
    expect(api.uploadImagesZip).not.toHaveBeenCalled();
  });

  it('opens the zip import when a zip is dropped on the page', async () => {
    render(Page);
    await screen.findByText('No datasets yet');

    const file = zip('dropped.zip');
    await fireEvent.drop(window, { dataTransfer: { types: ['Files'], files: [file] } });

    expect(await screen.findByDisplayValue('dropped')).toBeInTheDocument();
    expect(api.uploadCsv).not.toHaveBeenCalled();
  });

  it('shows the upload progress', async () => {
    api.uploadImagesZip.mockImplementation(
      (_file: File, options: { onProgress: (loaded: number, total: number) => void }) => {
        options.onProgress(50, 100);
        return new Promise(() => {});
      }
    );
    const { container } = render(Page);
    await openChoice('Pictures (a zip file)');

    await fireEvent.change(zipInput(container), { target: { files: [zip('a.zip', 100)] } });
    await fireEvent.click(await screen.findByRole('button', { name: 'Import' }));

    const bar = await screen.findByRole('progressbar');
    expect(bar).toHaveAttribute('aria-valuenow', '50');
    expect(screen.getByText('Uploading 50%')).toBeInTheDocument();
  });

  it('shows a translated message when the server rejects the zip', async () => {
    api.uploadImagesZip.mockRejectedValue(new ApiError(413, 'image.archive_too_large'));
    const { container } = render(Page);
    await openChoice('Pictures (a zip file)');

    await fireEvent.change(zipInput(container), { target: { files: [zip('big.zip')] } });
    await fireEvent.click(await screen.findByRole('button', { name: 'Import' }));

    expect(
      await screen.findByText('The zip file is larger than the server allows.')
    ).toBeInTheDocument();
  });

  it('asks for a project when none is selected', async () => {
    api.uploadImagesZip.mockResolvedValue({ dataset_id: 5, version_id: 5, job_id: 9 });
    projects.current = null;
    const { container } = render(Page);
    await openChoice('Pictures (a zip file)');

    await fireEvent.change(zipInput(container), { target: { files: [zip('a.zip')] } });
    await fireEvent.click(await screen.findByRole('button', { name: 'Import' }));

    expect(await screen.findByText('Choose a project first.')).toBeInTheDocument();
    expect(api.uploadImagesZip).not.toHaveBeenCalled();
  });
});

describe('Import pictures from a server folder', () => {
  it('sends the chosen root, path and name', async () => {
    api.listImageFolders.mockResolvedValue([
      { root: 0, path: 'cats' },
      { root: 1, path: 'data/dogs' }
    ]);
    api.importImageFolder.mockResolvedValue({ dataset_id: 6, version_id: 6, job_id: 10 });
    render(Page);
    await openChoice('Pictures from a folder on the server');

    const select = await screen.findByRole('combobox', { name: 'Folder' });
    await fireEvent.change(select, { target: { value: '1' } });
    expect(await screen.findByDisplayValue('dogs')).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('button', { name: 'Import' }));

    await waitFor(() => expect(api.importImageFolder).toHaveBeenCalledTimes(1));
    expect(api.importImageFolder).toHaveBeenCalledWith({
      projectId: 1,
      name: 'dogs',
      root: 1,
      path: 'data/dogs'
    });
  });

  it('shows the empty state when no folder is available', async () => {
    api.listImageFolders.mockResolvedValue([]);
    render(Page);
    await openChoice('Pictures from a folder on the server');

    expect(await screen.findByText('No folder is available')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Import' })).toBeDisabled();
  });

  it('treats 403 as having no folder instead of an error', async () => {
    api.listImageFolders.mockRejectedValue(new ApiError(403, 'auth.forbidden'));
    render(Page);
    await openChoice('Pictures from a folder on the server');

    expect(await screen.findByText('No folder is available')).toBeInTheDocument();
    expect(screen.queryByText('Could not load the folders.')).not.toBeInTheDocument();
  });

  it('offers a retry when the folders cannot be loaded', async () => {
    api.listImageFolders.mockRejectedValueOnce(new ApiError(500, 'api.error'));
    api.listImageFolders.mockResolvedValue([{ root: 0, path: 'cats' }]);
    render(Page);
    await openChoice('Pictures from a folder on the server');

    expect(await screen.findByText('Could not load the folders.')).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByRole('combobox', { name: 'Folder' })).toBeInTheDocument();
  });

  it('shows the server refusal for a folder that is not allowed', async () => {
    api.listImageFolders.mockResolvedValue([{ root: 0, path: 'secret' }]);
    api.importImageFolder.mockRejectedValue(new ApiError(403, 'connector.path_not_allowed'));
    render(Page);
    await openChoice('Pictures from a folder on the server');

    await fireEvent.change(await screen.findByRole('combobox', { name: 'Folder' }), {
      target: { value: '0' }
    });
    await fireEvent.click(screen.getByRole('button', { name: 'Import' }));

    expect(
      await screen.findByText('That file is not in a folder the administrator allowed.')
    ).toBeInTheDocument();
  });
});

describe('Dataset list for pictures', () => {
  it('labels a picture dataset and a table dataset differently', async () => {
    const image: Dataset = {
      id: 1,
      name: 'flowers',
      kind: 'image',
      created_by: null,
      created_at: '2026-12-09T10:00:00Z',
      latest: version()
    };
    const table: Dataset = { ...image, id: 2, name: 'sensors', kind: undefined };
    api.listDatasets.mockResolvedValue({ items: [image, table], total: 2 });
    render(Page);

    const labels = await screen.findAllByText('Pictures');
    expect(labels).toHaveLength(1);
  });

  it('shows skipped-picture warnings with their count and the class error', async () => {
    const warned: Dataset = {
      id: 1,
      name: 'flowers',
      kind: 'image',
      created_by: null,
      created_at: '2026-12-09T10:00:00Z',
      latest: version({ warnings: ['image.skipped.corrupt:3', 'dataset.encoding_replaced'] })
    };
    const failed: Dataset = {
      ...warned,
      id: 2,
      name: 'tiny',
      latest: version({ status: 'failed', error_code: 'image.too_few_classes' })
    };
    api.listDatasets.mockResolvedValue({ items: [warned, failed], total: 2 });
    render(Page);

    expect(await screen.findByText('3 damaged pictures were skipped.')).toBeInTheDocument();
    expect(screen.getByText(/could not be read and were replaced/)).toBeInTheDocument();
    expect(screen.getByText('At least 2 classes are needed.')).toBeInTheDocument();
  });
});
