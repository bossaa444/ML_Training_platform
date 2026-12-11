<script lang="ts">
  import { onMount } from 'svelte';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { ApiError } from '#lib/api/client.js';
  import { getDataset, type DatasetDetail } from '#lib/api/datasets.js';
  import {
    STEP_OPS,
    listRecipes,
    previewRecipe,
    saveRecipe,
    type Preview,
    type SavedRecipe,
    type StepOp
  } from '#lib/api/prepare.js';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import PreviewTable from '#lib/components/PreviewTable.svelte';
  import StepEditor from '#lib/components/StepEditor.svelte';
  import { describeError } from '#lib/errors.js';
  import { pickVersion, requestedVersion, withQuery } from '#lib/explore/versions.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import {
    describeStep,
    fromStep,
    newStep,
    problemText,
    toRecipe,
    type Item
  } from '#lib/prepare/steps.svelte.js';

  const datasetId = $derived(Number(page.params.id));

  let detail = $state<DatasetDetail | null>(null);
  let loading = $state(true);
  let loadFailed = $state(false);

  const version = $derived(
    pickVersion(detail?.versions ?? [], requestedVersion(page.url.searchParams))
  );
  const isReady = $derived(version?.status === 'ready');
  const baseColumns = $derived(version?.columns ?? []);
  const tag = $derived(localeTag());

  async function load() {
    try {
      detail = await getDataset(datasetId);
      loadFailed = false;
    } catch {
      loadFailed = true;
    } finally {
      loading = false;
    }
  }

  // ---- the steps --------------------------------------------------------------------------

  let nextId = 1;
  const makeId = () => nextId++;
  let items = $state<Item[]>([]);
  let selected = $state(0); // how many steps the preview includes; 0 is the original data
  let editing = $state<number | null>(null); // id of the step whose form is open
  let addOpen = $state(false);

  const recipe = $derived(toRecipe(items));

  let preview = $state<Preview | null>(null);
  let previewing = $state(false);
  let previewError = $state<string | null>(null);
  let latest = 0;

  $effect(() => {
    if (!version || version.status !== 'ready') return;
    const body = recipe;
    const upto = Math.min(selected, body.steps.length);
    const id = datasetId;
    const number = version.version;
    const timer = setTimeout(async () => {
      const mine = ++latest;
      previewing = true;
      try {
        const result = await previewRecipe(id, number, body, upto);
        if (mine === latest) {
          preview = result;
          previewError = null;
        }
      } catch (error) {
        if (mine === latest) previewError = describeError(error);
      } finally {
        if (mine === latest) previewing = false;
      }
    }, 300);
    return () => clearTimeout(timer);
  });

  /** The columns going into step `index`, as far as the server has worked them out. */
  function columnsAt(index: number) {
    const schemas = preview?.schemas;
    if (!schemas || schemas.length === 0) return baseColumns;
    return schemas[Math.min(index, schemas.length - 1)];
  }

  const problem = $derived(preview?.problem ?? null);
  const problemStep = $derived(problem?.step ?? null);

  function add(op: StepOp) {
    const item: Item = { id: makeId(), step: newStep(op, columnsAt(items.length)) };
    items.push(item);
    editing = item.id;
    selected = items.length;
    addOpen = false;
  }

  function move(index: number, by: -1 | 1) {
    const target = index + by;
    if (target < 0 || target >= items.length) return;
    [items[index], items[target]] = [items[target], items[index]];
    if (selected === index + 1) selected = target + 1;
    else if (selected === target + 1) selected = index + 1;
  }

  function remove(index: number) {
    const [gone] = items.splice(index, 1);
    if (editing === gone.id) editing = null;
    selected = Math.min(selected, items.length);
  }

  function toggleEdit(id: number) {
    editing = editing === id ? null : id;
  }

  // ---- steps copied from another dataset --------------------------------------------------

  let saved = $state<SavedRecipe[]>([]);
  let copyChoice = $state('');

  onMount(() => {
    void listRecipes()
      .then((list) => (saved = list))
      .catch(() => {});
  });

  function copyFrom(value: string) {
    const source = saved[Number(value)];
    copyChoice = '';
    if (!source) return;
    for (const step of source.recipe.steps) {
      items.push({ id: makeId(), step: fromStep(step, makeId) });
    }
    selected = items.length;
  }

  // ---- saving -----------------------------------------------------------------------------

  let saving = $state(false);
  let saveError = $state<string | null>(null);
  const canSave = $derived(items.length > 0 && preview !== null && !problem && !saving);

  async function save() {
    if (!version) return;
    saving = true;
    saveError = null;
    try {
      const made = await saveRecipe(datasetId, version.version, recipe);
      const address = withQuery(resolve('/datasets/[id]', { id: String(datasetId) }), {
        v: made.version
      });
      // eslint-disable-next-line svelte/no-navigation-without-resolve -- the path comes from resolve(); only a query string is added
      await goto(address);
    } catch (error) {
      if (error instanceof ApiError && error.code === 'recipe.invalid') {
        const step = typeof error.params.step === 'number' ? error.params.step : null;
        const text = problemText({
          step,
          reason: String(error.params.reason ?? ''),
          detail: String(error.params.detail ?? '')
        });
        saveError = step === null ? text : t('prepare.saveInvalid', { n: step + 1, problem: text });
      } else {
        saveError = describeError(error);
      }
    } finally {
      saving = false;
    }
  }

  $effect(() => {
    void datasetId;
    loading = true;
    void load();
  });

  const shownRows = $derived(preview?.rows.length ?? 0);
</script>

<p class="back">
  <a href={resolve('/datasets/[id]', { id: String(datasetId) })}>
    <Icon name="chevron-left" size={16} />
    {t('prepare.back')}
  </a>
</p>

{#if loading}
  <p class="muted" role="status">{t('explore.loading')}</p>
{:else if loadFailed || !detail || !version}
  <p class="problem-box" role="alert">
    <Icon name="alert" size={18} />
    {t('explore.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else if !isReady}
  <p class="problem-box" role="alert">
    <Icon name="alert" size={18} />
    {t('error.dataset.not_ready')}
  </p>
{:else if !canEdit()}
  <p class="muted" role="status">{t('project.readOnly')}</p>
{:else}
  <header class="head">
    <div>
      <h1>{t('prepare.title')}</h1>
      <p class="muted">
        <IdBand kind="DS" n={detail.id} name={detail.name} />
      </p>
      <p class="muted measure">{t('prepare.subtitle', { version: version.version })}</p>
    </div>
    <div class="save">
      <button type="button" class="btn btn-primary" disabled={!canSave} onclick={save}>
        {saving ? t('prepare.saving') : t('prepare.save')}
      </button>
    </div>
  </header>

  {#if saveError}
    <p class="problem-box" role="alert">
      <Icon name="alert" size={18} />
      {saveError}
    </p>
  {/if}

  <div class="layout">
    <section class="steps" aria-label={t('prepare.steps')}>
      <div class="steps-head">
        <h2>{t('prepare.steps')}</h2>
        <details class="add" bind:open={addOpen}>
          <summary class="btn">
            <Icon name="plus" size={16} />
            {t('prepare.add')}
          </summary>
          <ul class="menu">
            {#each STEP_OPS as op (op)}
              <li>
                <button type="button" onclick={() => add(op)}>{t(`prepare.step.${op}`)}</button>
              </li>
            {/each}
          </ul>
        </details>
      </div>

      {#if saved.length > 0}
        <label class="copy">
          <span class="sr-only">{t('prepare.copy')}</span>
          <select value={copyChoice} onchange={(event) => copyFrom(event.currentTarget.value)}>
            <option value="">{t('prepare.copy')}</option>
            {#each saved as source, i (i)}
              <option value={String(i)}>
                {t('prepare.copy.option', {
                  dataset: source.dataset_name,
                  version: source.version,
                  steps: source.recipe.steps.length
                })}
              </option>
            {/each}
          </select>
        </label>
      {/if}

      <ol class="list">
        <li class="step" aria-current={selected === 0 ? 'true' : undefined}>
          <div class="row">
            <button type="button" class="pick" onclick={() => (selected = 0)}>
              <span class="no" aria-hidden="true">0</span>
              <span class="what">{t('prepare.original')}</span>
            </button>
          </div>
        </li>
        {#each items as item, index (item.id)}
          {@const bad = problemStep === index}
          <li class="step" class:bad aria-current={selected === index + 1 ? 'true' : undefined}>
            <div class="row">
              <button type="button" class="pick" onclick={() => (selected = index + 1)}>
                <span class="no" aria-hidden="true">{index + 1}</span>
                <span class="what">{describeStep(item.step)}</span>
              </button>
              <div class="tools">
                <button
                  type="button"
                  class="tool"
                  aria-expanded={editing === item.id}
                  aria-label={t('prepare.edit')}
                  title={t('prepare.edit')}
                  onclick={() => toggleEdit(item.id)}
                >
                  <Icon name="edit" size={16} />
                </button>
                <button
                  type="button"
                  class="tool"
                  aria-label={t('prepare.moveUp')}
                  title={t('prepare.moveUp')}
                  disabled={index === 0}
                  onclick={() => move(index, -1)}
                >
                  <Icon name="arrow-up" size={16} />
                </button>
                <button
                  type="button"
                  class="tool"
                  aria-label={t('prepare.moveDown')}
                  title={t('prepare.moveDown')}
                  disabled={index === items.length - 1}
                  onclick={() => move(index, 1)}
                >
                  <Icon name="arrow-down" size={16} />
                </button>
                <button
                  type="button"
                  class="tool"
                  aria-label={t('prepare.remove')}
                  title={t('prepare.remove')}
                  onclick={() => remove(index)}
                >
                  <Icon name="trash" size={16} />
                </button>
              </div>
            </div>
            {#if bad && problem && editing !== item.id}
              <p class="why" role="alert">
                <Icon name="alert" size={16} />
                <span>{problemText(problem)}</span>
              </p>
            {/if}
            {#if editing === item.id}
              <StepEditor
                bind:step={item.step}
                columns={columnsAt(index)}
                problem={bad ? problem : null}
              />
            {/if}
          </li>
        {/each}
      </ol>

      {#if items.length === 0}
        <p class="muted empty">{t('prepare.empty')}</p>
      {/if}
    </section>

    <section
      class="result"
      aria-label={t('prepare.result', { n: selected })}
      aria-busy={previewing}
    >
      <div class="result-head">
        <h2>
          {selected === 0 ? t('prepare.result.original') : t('prepare.result', { n: selected })}
        </h2>
        {#if previewing}
          <span class="muted" role="status">{t('prepare.result.loading')}</span>
        {:else if preview}
          <span class="muted">
            {t('prepare.result.summary', {
              rows: preview.total === null ? '–' : formatCount(preview.total, tag),
              columns: formatCount(preview.columns.length, tag)
            })}
            {#if preview.total !== null && preview.total > shownRows}
              · {t('prepare.result.first', { count: shownRows })}
            {/if}
          </span>
        {/if}
      </div>

      {#if previewError}
        <p class="problem-box" role="alert">
          <Icon name="alert" size={18} />
          {previewError}
        </p>
      {/if}
      {#if problem && problemStep !== null && problemStep < selected}
        <p class="note" role="status">
          <Icon name="alert" size={16} />
          {t('prepare.result.stopped', { n: preview?.shown_after ?? 0, m: problemStep + 1 })}
        </p>
      {:else if problem && problemStep === null}
        <p class="problem-box" role="alert">
          <Icon name="alert" size={18} />
          {problemText(problem)}
        </p>
      {/if}

      {#if preview}
        {#if preview.total === 0}
          <p class="muted">{t('prepare.result.none')}</p>
        {/if}
        <div class="table-wrap">
          <PreviewTable
            columns={preview.columns}
            rows={preview.rows}
            label={t('explore.grid.label')}
          />
        </div>
      {:else if !previewError}
        <p class="muted" role="status">{t('prepare.result.loading')}</p>
      {/if}
    </section>
  </div>
{/if}

<style>
  .back {
    margin-bottom: var(--s-3);
  }

  .back a {
    display: inline-flex;
    align-items: center;
    gap: var(--s-1);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--s-4);
    margin-bottom: var(--s-4);
  }

  .head .muted {
    margin-top: var(--s-1);
  }

  .problem-box {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    margin-bottom: var(--s-4);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .note {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    margin-bottom: var(--s-3);
    padding: var(--s-2) var(--s-3);
    border: 1px solid var(--c-warn);
    border-radius: var(--r-2);
    background: var(--c-warn-tint);
    color: var(--c-warn);
  }

  .layout {
    display: grid;
    grid-template-columns: minmax(20rem, 26rem) minmax(0, 1fr);
    gap: var(--s-5);
    align-items: start;
  }

  .steps,
  .result {
    min-width: 0;
  }

  .steps-head,
  .result-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-3);
    margin-bottom: var(--s-3);
  }

  .result-head {
    flex-wrap: wrap;
  }

  .add {
    position: relative;
  }

  .add summary {
    list-style: none;
    cursor: pointer;
  }

  .add summary::-webkit-details-marker {
    display: none;
  }

  .menu {
    position: absolute;
    right: 0;
    z-index: 5;
    min-width: 16rem;
    margin: var(--s-1) 0 0;
    padding: var(--s-1);
    list-style: none;
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    box-shadow: var(--shadow-pop);
  }

  .menu button {
    width: 100%;
    padding: var(--s-2) var(--s-3);
    border: 0;
    border-radius: var(--r-1);
    background: transparent;
    color: var(--c-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .menu button:hover {
    background: var(--c-ground);
  }

  .copy select {
    width: 100%;
    min-height: 2.25rem;
    margin-bottom: var(--s-3);
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .list {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .step {
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .step[aria-current='true'] {
    border-color: var(--c-select);
    background: var(--c-select-tint);
    outline: 1px solid var(--c-select);
    outline-offset: -1px;
  }

  .step.bad {
    border-color: var(--c-err);
  }

  .row {
    display: flex;
    align-items: stretch;
  }

  .pick {
    display: flex;
    flex: 1;
    gap: var(--s-3);
    align-items: flex-start;
    min-width: 0;
    padding: var(--s-2) var(--s-3);
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .no {
    min-width: 1.25rem;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
    line-height: 1.55rem;
    text-align: right;
  }

  .what {
    min-width: 0;
    overflow-wrap: anywhere;
  }

  .tools {
    display: flex;
    align-items: flex-start;
    padding: var(--s-1);
  }

  .tool {
    display: grid;
    place-items: center;
    width: 1.75rem;
    height: 1.75rem;
    padding: 0;
    border: 0;
    border-radius: var(--r-1);
    background: transparent;
    color: var(--c-text-muted);
    cursor: pointer;
  }

  .tool:hover:not(:disabled) {
    background: var(--c-ground);
    color: var(--c-text);
  }

  .tool:disabled {
    opacity: 0.35;
    cursor: not-allowed;
  }

  .why {
    display: flex;
    gap: var(--s-2);
    margin: 0;
    padding: 0 var(--s-3) var(--s-2) calc(var(--s-3) + 1.25rem + var(--s-3));
    color: var(--c-err);
    font-size: var(--fs-xs);
  }

  .empty {
    margin-top: var(--s-3);
  }

  .result {
    position: sticky;
    top: var(--s-4);
  }

  .table-wrap {
    max-height: calc(100vh - var(--topbar-h) - 14rem);
    min-height: 12rem;
    display: flex;
  }

  .table-wrap :global(.scroll) {
    flex: 1;
  }

  @media (max-width: 1100px) {
    .layout {
      grid-template-columns: minmax(0, 1fr);
    }

    .result {
      position: static;
    }
  }
</style>
