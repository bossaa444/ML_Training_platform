<script lang="ts">
  import { untrack } from 'svelte';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { datasetKind, getDataset, type DatasetDetail } from '#lib/api/datasets.js';
  import {
    createRun,
    getTrainingSystem,
    listModels,
    recommendModels,
    suggestTask,
    type Goal,
    type ModelInfo,
    type Task,
    type TrainingSystem
  } from '#lib/api/training.js';
  import ColumnChecklist from '#lib/components/ColumnChecklist.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import ImageTrainForm from '#lib/components/ImageTrainForm.svelte';
  import ParamField from '#lib/components/ParamField.svelte';
  import { describeError } from '#lib/errors.js';
  import { kindOfType } from '#lib/explore/columns.js';
  import { pickVersion, requestedVersion } from '#lib/explore/versions.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { changedParams, GOALS, modelName, TASKS } from '#lib/training/models.js';

  const datasetId = $derived(Number(page.params.id));
  const tag = $derived(localeTag());

  let detail = $state<DatasetDetail | null>(null);
  let loading = $state(true);
  let loadFailed = $state(false);
  let models = $state<ModelInfo[]>([]);
  let system = $state<TrainingSystem | null>(null);

  const version = $derived(
    pickVersion(detail?.versions ?? [], requestedVersion(page.url.searchParams))
  );
  const isReady = $derived(version?.status === 'ready');
  const columns = $derived(version?.columns ?? []);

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

  $effect(() => {
    void datasetId;
    loading = true;
    void load();
  });

  $effect(() => {
    void listModels()
      .then((list) => (models = list))
      .catch(() => {});
    void getTrainingSystem()
      .then((s) => (system = s))
      .catch(() => {});
  });

  // ---- the target and the kind of problem -------------------------------------------------

  let target = $state('');
  let task = $state<Task>('classification');
  let taskReason = $state<string | null>(null);
  let taskGuessed = $state(false);
  let distinctValues = $state(0);

  const featureColumns = $derived(columns.filter((c) => c.name !== target));
  let features = $state<string[]>([]);

  $effect(() => {
    const chosen = target;
    const id = datasetId;
    const number = version?.version;
    // the same list of columns again, with the target taken out
    untrack(() => (features = columns.filter((c) => c.name !== chosen).map((c) => c.name)));
    if (!chosen || number === undefined) return;
    void suggestTask(id, chosen, number)
      .then((s) => {
        if (chosen !== target) return;
        task = s.task;
        taskReason = s.reason;
        taskGuessed = true;
        distinctValues = s.distinct;
      })
      .catch(() => {
        taskReason = null;
      });
  });

  function chooseTask(next: Task) {
    task = next;
    taskGuessed = false;
  }

  // ---- the model --------------------------------------------------------------------------

  let goal = $state<Goal>('balanced');
  let recommended = $state<string[]>([]);
  let model = $state('');

  const available = $derived(models.filter((m) => m.tasks.includes(task)));
  const others = $derived(available.filter((m) => !recommended.includes(m.id)));
  const picked = $derived(available.find((m) => m.id === model) ?? null);
  const hasText = $derived(featureColumns.some((c) => kindOfType(c.type) === 'text'));

  $effect(() => {
    const rows = version?.rows ?? 0;
    const wanted = { task, goal, hasText, ready: Boolean(target) && models.length > 0 };
    if (!wanted.ready) return;
    void recommendModels({
      rows,
      has_categorical: wanted.hasText,
      goal: wanted.goal,
      skill_level: 'intermediate',
      task: wanted.task
    })
      .then((r) => {
        recommended = r.models;
        const still = untrack(() => model);
        if (!available.some((m) => m.id === still)) model = r.models[0] ?? '';
      })
      .catch(() => {
        recommended = [];
      });
  });

  // ---- settings ---------------------------------------------------------------------------

  let testPercent = $state(20);
  let seed = $state(42);
  let useGpu = $state(true);
  let paramValues = $state<Record<string, unknown>>({});

  const specs = $derived(picked?.params[task] ?? []);
  const defaults = $derived(picked?.defaults[task] ?? {});
  const gpuName = $derived(system?.gpus[0]?.name ?? null);
  const canUseGpu = $derived(
    Boolean(gpuName) && system?.gpu_mode !== 'off' && picked?.gpu === true
  );

  $effect(() => {
    const fresh = $state.snapshot(defaults);
    untrack(() => (paramValues = structuredClone(fresh)));
  });

  // ---- sending it -------------------------------------------------------------------------

  let submitting = $state(false);
  let failure = $state<string | null>(null);
  const canStart = $derived(
    isReady && Boolean(target) && Boolean(model) && features.length > 0 && !submitting
  );

  async function start() {
    if (!version) return;
    submitting = true;
    failure = null;
    try {
      const everyColumn = features.length === featureColumns.length;
      const created = await createRun({
        dataset_id: datasetId,
        version: version.version,
        target,
        model,
        task,
        features: everyColumn ? undefined : $state.snapshot(features),
        params: changedParams($state.snapshot(paramValues), $state.snapshot(defaults)),
        test_size: testPercent / 100,
        seed,
        use_gpu: canUseGpu ? useGpu : false
      });
      await goto(
        resolve('/experiments/[id]/runs/[run]', {
          id: String(created.experiment_id),
          run: String(created.run_id)
        })
      );
    } catch (error) {
      failure = describeError(error);
    } finally {
      submitting = false;
    }
  }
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
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {t('explore.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else if !isReady}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {t('error.dataset.not_ready')}
  </p>
{:else if !canEdit()}
  <p class="muted" role="status">{t('project.readOnly')}</p>
{:else if datasetKind(detail) === 'image'}
  <ImageTrainForm {detail} {version} />
{:else}
  <header class="head">
    <h1>{t('train.title')}</h1>
    <p class="muted">
      <IdBand kind="DS" n={detail.id} name={detail.name} />
      · v{version.version} · {t('explore.meta', {
        rows: formatCount(version.rows, tag),
        columns: formatCount(columns.length, tag),
        size: ''
      }).replace(/ · $/, '')}
    </p>
  </header>

  <form
    class="form"
    onsubmit={(event) => {
      event.preventDefault();
      void start();
    }}
  >
    <section aria-labelledby="h-target">
      <h2 id="h-target"><span class="no">1</span> {t('train.target')}</h2>
      <label class="field">
        <span class="sr-only">{t('train.target')}</span>
        <select bind:value={target}>
          <option value="">{t('train.target.choose')}</option>
          {#each columns as column (column.name)}
            <option value={column.name}>{column.name} ({column.type})</option>
          {/each}
        </select>
      </label>
      <p class="muted measure">{t('train.target.help')}</p>

      {#if target}
        <fieldset class="tasks">
          <legend>{t('train.task')}</legend>
          {#each TASKS as kind (kind)}
            <label class="choice">
              <input
                type="radio"
                name="task"
                value={kind}
                checked={task === kind}
                onchange={() => chooseTask(kind)}
              />
              <span>{t(`train.task.${kind}`)}</span>
            </label>
          {/each}
        </fieldset>
        {#if taskGuessed && taskReason}
          <p class="muted guess">
            <Icon name="check" size={16} />
            {t('train.task.guess', {
              task: t(`train.task.${task}`),
              why: t(`train.task.reason.${taskReason}`, { count: formatCount(distinctValues, tag) })
            })}
          </p>
        {/if}
      {/if}
    </section>

    <section aria-labelledby="h-model" class:off={!target}>
      <h2 id="h-model"><span class="no">2</span> {t('train.model')}</h2>
      <label class="field inline">
        <span>{t('train.goal')}</span>
        <select bind:value={goal} disabled={!target}>
          {#each GOALS as g (g)}
            <option value={g}>{t(`train.goal.${g}`)}</option>
          {/each}
        </select>
      </label>

      <fieldset class="models" disabled={!target}>
        <legend class="sr-only">{t('train.model')}</legend>
        {#each recommended as id (id)}
          {@const info = available.find((m) => m.id === id)}
          {#if info}
            <label class="model" class:picked={model === id}>
              <input type="radio" name="model" value={id} bind:group={model} />
              <span class="what">
                <span class="title">
                  {modelName(id)}
                  {#if id === recommended[0]}<span class="tag">{t('train.model.best')}</span>{/if}
                </span>
                <span class="muted">{t(`train.model.${id}`)}</span>
              </span>
              <span class="level" title={t(`train.complexity.${info.complexity}`)}>
                {t(`train.complexity.${info.complexity}`)}
              </span>
            </label>
          {/if}
        {/each}
      </fieldset>

      {#if others.length > 0}
        <label class="field inline">
          <span>{t('train.model.other')}</span>
          <select
            value={recommended.includes(model) ? '' : model}
            disabled={!target}
            onchange={(event) => {
              if (event.currentTarget.value) model = event.currentTarget.value;
            }}
          >
            <option value="">–</option>
            {#each others as info (info.id)}
              <option value={info.id}>{modelName(info.id)}</option>
            {/each}
          </select>
        </label>
      {/if}
      {#if picked && !recommended.includes(picked.id)}
        <p class="muted">{t(`train.model.${picked.id}`)}</p>
      {/if}
      {#if picked?.note}
        <p class="note">
          <Icon name="alert" size={16} />
          {t(`train.note.${picked.id}`)}
        </p>
      {/if}
    </section>

    <section aria-labelledby="h-settings" class:off={!target}>
      <h2 id="h-settings"><span class="no">3</span> {t('train.settings')}</h2>
      <div class="row">
        <label class="field">
          <span>{t('train.testSize', { percent: testPercent })}</span>
          <input type="range" min="5" max="50" step="5" bind:value={testPercent} />
        </label>
        <label class="field">
          <span>{t('train.seed')}</span>
          <input type="number" min="0" max="2147483647" step="1" bind:value={seed} />
          <span class="hint">{t('train.seed.help')}</span>
        </label>
      </div>
      {#if canUseGpu}
        <label class="choice">
          <input type="checkbox" bind:checked={useGpu} />
          <span>{t('train.gpu', { name: gpuName ?? '' })}</span>
        </label>
      {/if}

      <details class="advanced">
        <summary>{t('train.advanced')}</summary>

        <h3>{t('train.features')}</h3>
        <p class="muted measure">{t('train.features.help')}</p>
        <ColumnChecklist
          columns={featureColumns}
          bind:selected={features}
          label={t('train.features')}
        />
        <p class="muted">{t('train.features.count', { count: features.length })}</p>

        {#if specs.length > 0}
          <h3>{t('train.params')}</h3>
          <div class="params">
            {#each specs as spec (spec.name)}
              <ParamField {spec} bind:value={paramValues[spec.name]} />
            {/each}
          </div>
          <button
            type="button"
            class="btn"
            onclick={() => (paramValues = structuredClone($state.snapshot(defaults)))}
          >
            {t('train.params.reset')}
          </button>
        {/if}
      </details>
    </section>

    {#if failure}
      <p class="problem" role="alert">
        <Icon name="alert" size={18} />
        {failure}
      </p>
    {/if}

    <div class="actions">
      <button type="submit" class="btn btn-primary" disabled={!canStart}>
        {submitting ? t('train.starting') : t('train.start')}
      </button>
    </div>
  </form>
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
    margin-bottom: var(--s-5);
  }

  .head p {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    margin-top: var(--s-1);
  }

  .problem {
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

  .form {
    display: flex;
    flex-direction: column;
    gap: var(--s-6);
    max-width: 52rem;
  }

  section h2 {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    margin-bottom: var(--s-3);
  }

  .no {
    display: inline-grid;
    place-items: center;
    width: 1.5rem;
    height: 1.5rem;
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-1);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  section.off {
    opacity: 0.55;
  }

  h3 {
    margin: var(--s-4) 0 var(--s-2);
    font-size: var(--fs-sm);
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
  }

  .field.inline {
    flex-direction: row;
    align-items: center;
    gap: var(--s-3);
    margin: var(--s-3) 0;
  }

  .field > span:first-child {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  select,
  input[type='number'] {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .tasks {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-4);
    margin: var(--s-3) 0 0;
    padding: 0;
    border: 0;
  }

  .tasks legend {
    margin-bottom: var(--s-1);
    padding: 0;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  .choice {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    cursor: pointer;
  }

  .guess {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    margin-top: var(--s-2);
    font-size: var(--fs-xs);
  }

  .models {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    margin: 0;
    padding: 0;
    border: 0;
  }

  .model {
    display: flex;
    align-items: flex-start;
    gap: var(--s-3);
    padding: var(--s-3);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
    cursor: pointer;
  }

  .model.picked {
    border-color: var(--c-select);
    background: var(--c-select-tint);
    outline: 1px solid var(--c-select);
    outline-offset: -1px;
  }

  .what {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
  }

  .title {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    font-weight: 600;
  }

  .tag {
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-1);
    font-size: var(--fs-xs);
    font-weight: 500;
  }

  .level {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    white-space: nowrap;
  }

  .note {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    margin-top: var(--s-2);
    color: var(--c-warn);
    font-size: var(--fs-xs);
  }

  .row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
    gap: var(--s-4);
    margin-bottom: var(--s-3);
  }

  .hint {
    color: var(--c-text-faint);
    font-size: var(--fs-xs);
  }

  .advanced {
    margin-top: var(--s-4);
  }

  .advanced summary {
    width: max-content;
    color: var(--c-text-muted);
    cursor: pointer;
  }

  .params {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
    gap: var(--s-3);
    margin-bottom: var(--s-3);
  }

  .actions {
    padding-bottom: var(--s-6);
  }
</style>
