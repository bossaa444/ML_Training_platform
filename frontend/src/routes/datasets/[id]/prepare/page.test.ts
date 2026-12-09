import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { DatasetDetail, Version } from '#lib/api/datasets.js';
import type { Preview, Recipe } from '#lib/api/prepare.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({
  page: { params: { id: '4' }, url: new URL('http://localhost/datasets/4/prepare?v=1') }
}));
const navigation = vi.hoisted(() => ({ goto: vi.fn() }));
vi.mock('$app/navigation', () => navigation);

const datasetsApi = vi.hoisted(() => ({ getDataset: vi.fn() }));
vi.mock('#lib/api/datasets.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/datasets.js')>()),
  ...datasetsApi
}));

const prepareApi = vi.hoisted(() => ({
  previewRecipe: vi.fn(),
  saveRecipe: vi.fn(),
  listRecipes: vi.fn()
}));
vi.mock('#lib/api/prepare.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/prepare.js')>()),
  ...prepareApi
}));

const COLUMNS = [
  { name: 'id', type: 'BIGINT' },
  { name: 'name', type: 'VARCHAR' },
  { name: 'temp', type: 'DOUBLE' }
];

function version(overrides: Partial<Version> = {}): Version {
  return {
    id: 1,
    dataset_id: 4,
    version: 1,
    status: 'ready',
    original_filename: 'sensors.csv',
    source_bytes: 1000,
    encoding: 'utf-8',
    rows: 500,
    columns: COLUMNS,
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
  } as Version;
}

const detail = (v: Version = version()): DatasetDetail => ({
  id: 4,
  name: 'sensors',
  created_by: null,
  created_at: '2026-12-09T10:00:00Z',
  versions: [v]
});

/** What the server answers: the table after however many steps there are. */
function answer(recipe: Recipe, upto: number): Preview {
  let columns = COLUMNS;
  const schemas = [columns];
  for (const step of recipe.steps) {
    if (step.op === 'drop_columns') columns = columns.filter((c) => !step.columns.includes(c.name));
    schemas.push(columns);
  }
  const shown = columns;
  return {
    schemas,
    problem: null,
    shown_after: upto,
    columns: shown,
    rows: [[1, 'item 1', 1.5].slice(0, shown.length), [2, 'item 2', null].slice(0, shown.length)],
    total: 2
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  datasetsApi.getDataset.mockResolvedValue(detail());
  prepareApi.previewRecipe.mockImplementation(
    (_i: number, _v: number, recipe: Recipe, upto: number) => Promise.resolve(answer(recipe, upto))
  );
  prepareApi.listRecipes.mockResolvedValue([]);
  setLocale('en');
});

const addStep = async (name: string) => {
  await fireEvent.click(screen.getByText(name, { selector: 'button' }));
};

describe('Prepare page', () => {
  it('starts on the original data with nothing to save', async () => {
    render(Page);

    expect(await screen.findByText('Original data', { selector: 'h2' })).toBeInTheDocument();
    await waitFor(() =>
      expect(prepareApi.previewRecipe).toHaveBeenCalledWith(4, 1, { steps: [] }, 0)
    );
    expect(await screen.findByText('item 1')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save as new version' })).toBeDisabled();
    expect(screen.getByText(/No steps yet/)).toBeInTheDocument();
  });

  it('adds a step, previews it as the user fills it in, and then allows saving', async () => {
    render(Page);
    await screen.findByText('item 1');

    await addStep('Remove columns');
    expect(screen.getByText('Not finished yet')).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('checkbox', { name: /name/ }));

    await waitFor(() =>
      expect(prepareApi.previewRecipe).toHaveBeenLastCalledWith(
        4,
        1,
        { steps: [{ op: 'drop_columns', columns: ['name'] }] },
        1
      )
    );
    expect(await screen.findByText('Remove columns: name')).toBeInTheDocument();
    expect(await screen.findByText('Result after step 1')).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Save as new version' })).toBeEnabled()
    );
  });

  it('shows the original data again when the first row of the list is chosen', async () => {
    render(Page);
    await screen.findByText('item 1');
    await addStep('Remove duplicate rows');

    await fireEvent.click(screen.getByRole('button', { name: /Original data/ }));

    await waitFor(() =>
      expect(prepareApi.previewRecipe).toHaveBeenLastCalledWith(4, 1, expect.anything(), 0)
    );
  });

  it('points at the step that cannot run and keeps saving off', async () => {
    prepareApi.previewRecipe.mockImplementation((_i: number, _v: number, recipe: Recipe) =>
      Promise.resolve({
        ...answer(recipe, 0),
        problem: { step: 0, reason: 'unknown_column', detail: 'gone' }
      })
    );
    render(Page);
    await screen.findByText('item 1');
    await addStep('Remove duplicate rows');

    expect(await screen.findAllByText(/no column named "gone"/)).not.toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Save as new version' })).toBeDisabled();
  });

  it('moves and removes steps', async () => {
    render(Page);
    await screen.findByText('item 1');
    await addStep('Remove duplicate rows');
    await addStep('Remove columns');

    const steps = () =>
      screen.getAllByRole('listitem').filter((li) => li.classList.contains('step'));
    expect(steps()).toHaveLength(3); // the original row and two steps
    expect(within(steps()[1]).getByText('Remove duplicate rows')).toBeInTheDocument();

    await fireEvent.click(within(steps()[1]).getByRole('button', { name: 'Move down' }));
    expect(within(steps()[1]).getByText('Not finished yet')).toBeInTheDocument();

    await fireEvent.click(within(steps()[1]).getByRole('button', { name: 'Remove step' }));
    expect(steps()).toHaveLength(2);
  });

  it('saves and opens the new version', async () => {
    prepareApi.saveRecipe.mockResolvedValue({
      dataset_id: 4,
      version_id: 9,
      version: 2,
      job_id: 5
    });
    render(Page);
    await screen.findByText('item 1');
    await addStep('Remove duplicate rows');
    const save = screen.getByRole('button', { name: 'Save as new version' });
    await waitFor(() => expect(save).toBeEnabled());

    await fireEvent.click(save);

    await waitFor(() =>
      expect(prepareApi.saveRecipe).toHaveBeenCalledWith(4, 1, {
        steps: [{ op: 'dedupe', columns: [] }]
      })
    );
    await waitFor(() => expect(navigation.goto).toHaveBeenCalledWith('/datasets/4?v=2'));
  });

  it('says which step the server refused', async () => {
    prepareApi.saveRecipe.mockRejectedValue(
      new ApiError(422, 'recipe.invalid', { step: 0, reason: 'bad_value', detail: 'abc' })
    );
    render(Page);
    await screen.findByText('item 1');
    await addStep('Remove duplicate rows');
    const save = screen.getByRole('button', { name: 'Save as new version' });
    await waitFor(() => expect(save).toBeEnabled());

    await fireEvent.click(save);

    expect(await screen.findByText(/Step 1: "abc" does not fit/)).toBeInTheDocument();
    expect(navigation.goto).not.toHaveBeenCalled();
  });

  it('copies the steps of a recipe saved for another dataset', async () => {
    prepareApi.listRecipes.mockResolvedValue([
      {
        dataset_id: 2,
        dataset_name: 'other',
        version: 2,
        created_at: '2026-12-09T10:00:00Z',
        recipe: {
          steps: [
            { op: 'drop_columns', columns: ['name'] },
            { op: 'filter', conditions: [{ column: 'id', op: 'gt', value: '1' }] }
          ]
        }
      }
    ]);
    render(Page);
    await screen.findByText('item 1');

    const choose = await screen.findByRole('combobox');
    await fireEvent.change(choose, { target: { value: '0' } });

    expect(await screen.findByText('Remove columns: name')).toBeInTheDocument();
    expect(screen.getByText(/Keep rows where id is greater than 1/)).toBeInTheDocument();
  });

  it('will not prepare a version that is not ready', async () => {
    datasetsApi.getDataset.mockResolvedValue(detail(version({ status: 'processing' })));
    render(Page);

    expect(await screen.findByText('This dataset is not ready yet.')).toBeInTheDocument();
    expect(prepareApi.previewRecipe).not.toHaveBeenCalled();
  });
});
