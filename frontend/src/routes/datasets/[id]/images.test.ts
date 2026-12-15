import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  imageUrl,
  type DatasetDetail,
  type ImageProfile,
  type ProfileState,
  type RowsPage,
  type RowsQuery,
  type Version
} from '#lib/api/datasets.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '9' }, url: new URL('http://localhost/datasets/9') }
}));

const api = vi.hoisted(() => ({
  getDataset: vi.fn(),
  getRows: vi.fn(),
  getImageProfile: vi.fn(),
  startProfile: vi.fn()
}));
vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...api
}));

const perms = vi.hoisted(() => ({ edit: true }));
vi.mock('#lib/permissions.svelte.js', () => ({
  canEdit: () => perms.edit,
  canManage: () => perms.edit
}));

function version(overrides: Partial<Version> = {}): Version {
  return {
    id: 1,
    dataset_id: 9,
    version: 1,
    status: 'ready',
    original_filename: 'flowers.zip',
    source_bytes: 1000,
    encoding: null,
    rows: 120,
    columns: [
      { name: 'path', type: 'VARCHAR' },
      { name: 'label', type: 'VARCHAR' }
    ],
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

const detail = (v: Version = version()): DatasetDetail => ({
  id: 9,
  name: 'flowers',
  kind: 'image',
  created_by: null,
  created_at: '2026-12-09T10:00:00Z',
  versions: [v]
});

const profile = (overrides: Partial<ImageProfile> = {}): ImageProfile => ({
  kind: 'image',
  images: 120,
  labeled: true,
  classes: [
    { label: 'tulip', count: 70 },
    { label: 'daisy', count: 50 }
  ],
  width: { min: 64, max: 512, mean: 256.5, median: 240 },
  height: { min: 48, max: 400, mean: 200, median: 190 },
  formats: { jpeg: 100, png: 20 },
  skipped: { corrupt: 3 },
  ...overrides
});

const state = (
  overrides: Partial<ProfileState<ImageProfile>> = {}
): ProfileState<ImageProfile> => ({
  status: 'ready',
  progress: 1,
  error_code: null,
  job_id: null,
  profile: profile(),
  ...overrides
});

function rowsFor(query: RowsQuery): RowsPage {
  const wanted = query.filters?.find((f) => f.column === 'label')?.value;
  const all = Array.from({ length: 120 }, (_, i) => {
    const label = i < 70 ? 'tulip' : 'daisy';
    return [`${label}/img${i}.jpg`, label];
  }).filter((row) => !wanted || row[1] === wanted);
  return {
    columns: ['path', 'label'],
    total: all.length,
    rows: all.slice(query.offset, query.offset + query.limit)
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  perms.edit = true;
  api.getDataset.mockResolvedValue(detail());
  api.getImageProfile.mockResolvedValue(state());
  api.getRows.mockImplementation((_id: number, _v: number, query: RowsQuery) =>
    Promise.resolve(rowsFor(query))
  );
  setLocale('en');
});

describe('Picture dataset page: overview', () => {
  it('shows the kind, labeled badge, class table with counts and the statistics', async () => {
    render(Page);

    const table = await screen.findByRole('table', { name: 'Classes' });
    const rows = within(table).getAllByRole('row');
    // sorted by label: daisy before tulip
    expect(within(rows[1]).getByText('daisy')).toBeInTheDocument();
    expect(within(rows[1]).getByText('50')).toBeInTheDocument();
    expect(within(rows[2]).getByText('tulip')).toBeInTheDocument();
    expect(within(rows[2]).getByText('70')).toBeInTheDocument();

    expect(screen.getByText('Labeled')).toBeInTheDocument();
    expect(screen.getAllByText('Pictures').length).toBeGreaterThan(0);
    expect(screen.getAllByText('120 pictures · 2 classes').length).toBeGreaterThan(0);
    expect(screen.getByText('256.5')).toBeInTheDocument();
    expect(screen.getByText('jpeg')).toBeInTheDocument();
    expect(screen.getByText('3 damaged pictures were skipped.')).toBeInTheDocument();
  });

  it('has no prepare action and no table summary tab, and does not read the table yet', async () => {
    render(Page);
    await screen.findByRole('table', { name: 'Classes' });

    expect(screen.queryByRole('link', { name: 'Prepare data' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Column summary' })).not.toBeInTheDocument();
    expect(api.getRows).not.toHaveBeenCalled();
  });

  it('links an editor to training when the pictures are labeled', async () => {
    render(Page);

    const link = await screen.findByRole('link', { name: 'Train a picture classifier' });
    expect(link.getAttribute('href')).toContain('/datasets/9/train');
  });

  it('does not offer training to a viewer', async () => {
    perms.edit = false;
    render(Page);
    await screen.findByRole('table', { name: 'Classes' });

    expect(screen.queryByRole('link', { name: 'Train a picture classifier' })).toBeNull();
  });

  it('shows progress while the pictures are being summarised', async () => {
    api.getImageProfile.mockResolvedValue(
      state({ status: 'processing', progress: 0.25, profile: null })
    );
    render(Page);

    expect(await screen.findByText('Summarising the pictures…')).toBeInTheDocument();
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '25');
    expect(screen.queryByRole('link', { name: 'Train a picture classifier' })).toBeNull();
  });

  it('offers to start a summary that was never made', async () => {
    api.getImageProfile.mockResolvedValue(state({ status: 'none', profile: null }));
    api.startProfile.mockResolvedValue(state({ status: 'processing', profile: null }));
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Calculate summary' }));
    await waitFor(() => expect(api.startProfile).toHaveBeenCalledWith(9, 1));
    expect(await screen.findByText('Summarising the pictures…')).toBeInTheDocument();
  });

  it('offers a retry when the summary cannot be loaded', async () => {
    api.getImageProfile.mockRejectedValueOnce(new Error('down'));
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
    expect(await screen.findByRole('table', { name: 'Classes' })).toBeInTheDocument();
  });
});

describe('Picture dataset page: gallery', () => {
  async function openGallery() {
    render(Page);
    await screen.findByRole('table', { name: 'Classes' });
    await fireEvent.click(screen.getByRole('tab', { name: 'Pictures' }));
  }

  it('shows a page of thumbnails with addresses from imageUrl', async () => {
    await openGallery();

    const images = await screen.findAllByRole('img');
    expect(images.length).toBe(48);
    expect(images[0].getAttribute('src')).toBe(imageUrl(9, 1, 'tulip/img0.jpg', 'thumb'));
    expect(images[0].getAttribute('loading')).toBe('lazy');
    expect(images[0].getAttribute('alt')).toBe('Picture img0.jpg of class tulip');
    expect(api.getRows).toHaveBeenCalledWith(
      9,
      1,
      expect.objectContaining({ offset: 0, limit: 48, filters: [] })
    );
  });

  it('loads the next page on "Show more"', async () => {
    await openGallery();
    await screen.findAllByRole('img');

    await fireEvent.click(screen.getByRole('button', { name: 'Show more' }));
    await waitFor(() => expect(screen.getAllByRole('img').length).toBe(96));
    expect(api.getRows).toHaveBeenLastCalledWith(9, 1, expect.objectContaining({ offset: 48 }));
  });

  it('asks the server for one class when the class filter changes', async () => {
    await openGallery();
    await screen.findAllByRole('img');

    await fireEvent.change(screen.getByLabelText('Class'), { target: { value: 'daisy' } });

    await waitFor(() =>
      expect(api.getRows).toHaveBeenLastCalledWith(
        9,
        1,
        expect.objectContaining({
          offset: 0,
          filters: [{ column: 'label', op: 'eq', value: 'daisy' }]
        })
      )
    );
    await waitFor(() => expect(screen.getAllByRole('img').length).toBe(48));
    expect(screen.getAllByRole('img')[0].getAttribute('alt')).toContain('daisy');
  });

  it('opens a picture full size and closes it with Escape or the close button', async () => {
    await openGallery();
    const [first] = await screen.findAllByRole('img');

    await fireEvent.click(first.closest('button') as HTMLElement);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('img').getAttribute('src')).toBe(
      imageUrl(9, 1, 'tulip/img0.jpg', 'full')
    );

    await fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await fireEvent.click(first.closest('button') as HTMLElement);
    await fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('replaces a picture that fails to load with a placeholder', async () => {
    await openGallery();
    const [first] = await screen.findAllByRole('img');

    await fireEvent.error(first);

    await waitFor(() => expect(first.isConnected).toBe(false));
    expect(screen.getAllByRole('img').length).toBe(48);
  });

  it('says so when the rows cannot be loaded, and offers a retry', async () => {
    api.getRows.mockRejectedValue(new Error('down'));
    await openGallery();

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('says so when a class has no pictures', async () => {
    api.getRows.mockResolvedValue({ columns: ['path', 'label'], total: 0, rows: [] });
    await openGallery();

    expect(await screen.findByText('There are no pictures in this class.')).toBeInTheDocument();
  });
});

describe('Picture dataset page: unlabeled and manifest', () => {
  const unlabeled = () =>
    state({
      profile: profile({ labeled: false, classes: [] })
    });

  it('shows no class table and no train button for unlabeled pictures', async () => {
    api.getImageProfile.mockResolvedValue(unlabeled());
    render(Page);

    expect(await screen.findAllByText(/This dataset has no class folders/)).not.toHaveLength(0);
    expect(screen.queryByRole('table', { name: 'Classes' })).not.toBeInTheDocument();
    expect(screen.getByText('Unlabeled')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Train a picture classifier' })).toBeNull();
  });

  it('shows the gallery without a class filter or captions when unlabeled', async () => {
    api.getImageProfile.mockResolvedValue(unlabeled());
    api.getRows.mockResolvedValue({
      columns: ['path'],
      total: 1,
      rows: [['a/one.png']]
    });
    render(Page);
    await fireEvent.click(await screen.findByRole('tab', { name: 'Pictures' }));

    const img = await screen.findByRole('img');
    expect(img.getAttribute('alt')).toBe('one.png');
    expect(screen.queryByLabelText('Class')).not.toBeInTheDocument();
  });

  it('shows the manifest in the existing table on the Data tab', async () => {
    render(Page);
    await fireEvent.click(await screen.findByRole('tab', { name: 'Data' }));

    expect(await screen.findByText('tulip/img0.jpg')).toBeInTheDocument();
    expect(api.getRows).toHaveBeenCalledWith(9, 1, expect.objectContaining({ limit: 100 }));
  });
});
