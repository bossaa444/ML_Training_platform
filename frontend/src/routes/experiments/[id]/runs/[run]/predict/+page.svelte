<script lang="ts">
  import { onDestroy } from 'svelte';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import { listDatasets, type Dataset } from '#lib/api/datasets.js';
  import { cancelJob, followJob, type Job } from '#lib/api/jobs.js';
  import {
    getModel,
    modelDownloadPath,
    predictionDownloadPath,
    startBatchPredict,
    type OutputFormat,
    type ServedModel
  } from '#lib/api/serving.js';
  import Icon from '#lib/components/Icon.svelte';
  import ImageBatchPanel from '#lib/components/ImageBatchPanel.svelte';
  import ImagePredictPanel from '#lib/components/ImagePredictPanel.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import { describeError, messageFor, stageLabel } from '#lib/errors.js';
  import { formatBytes, formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { percent } from '#lib/jobs-format.js';
  import { modelName } from '#lib/training/models.js';

  const runId = $derived(Number(page.params.run));
  const experimentId = $derived(Number(page.params.id));
  const tag = $derived(localeTag());

  let model = $state<ServedModel | null>(null);
  let datasets = $state<Dataset[]>([]);
  let loading = $state(true);
  let failure = $state<string | null>(null);
  const isImage = $derived(model?.kind === 'image');

  let datasetId = $state<number | null>(null);
  let format = $state<OutputFormat>('csv');
  let probabilities = $state(false);
  let starting = $state(false);
  let startError = $state<string | null>(null);
  let job = $state<Job | null>(null);
  let stop: (() => void) | null = null;

  async function load() {
    loading = true;
    failure = null;
    try {
      const found = await getModel(runId);
      // Picture models list their own datasets in the batch panel.
      datasets = found.kind === 'image' ? [] : (await listDatasets(200)).items;
      model = found;
    } catch (error) {
      failure = describeError(error);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    void runId;
    void load();
  });

  onDestroy(() => stop?.());

  /** The columns a dataset lacks for this model, or null if its newest version is not ready. */
  function missingFor(dataset: Dataset): string[] | null {
    const version = dataset.latest;
    if (!model || !version || version.status !== 'ready' || !version.columns) return null;
    const columns = version.columns;
    return model.features
      .map((f) => f.name)
      .filter((name) => !columns.some((c) => c.name === name));
  }

  const options = $derived(
    datasets.flatMap((dataset) => {
      const missing = missingFor(dataset);
      return missing === null ? [] : [{ dataset, missing }];
    })
  );
  const chosen = $derived(options.find((o) => o.dataset.id === datasetId) ?? null);
  const running = $derived(job !== null && (job.status === 'queued' || job.status === 'running'));
  const canStart = $derived(
    chosen !== null && chosen.missing.length === 0 && !starting && !running
  );

  async function start() {
    if (!chosen) return;
    starting = true;
    startError = null;
    job = null;
    try {
      const created = await startBatchPredict(runId, {
        dataset_id: chosen.dataset.id,
        version: chosen.dataset.latest?.version,
        format,
        probabilities: probabilities && model?.classes != null
      });
      stop?.();
      stop = followJob(created.job_id, (next) => (job = next));
    } catch (error) {
      startError = describeError(error);
    } finally {
      starting = false;
    }
  }

  async function cancel() {
    if (job) await cancelJob(job.id).catch(() => {});
  }

  const rows = $derived(typeof job?.result?.rows === 'number' ? job.result.rows : 0);
</script>

<p class="back">
  <a
    href={resolve('/experiments/[id]/runs/[run]', { id: String(experimentId), run: String(runId) })}
  >
    <Icon name="chevron-left" size={16} />
    {t('predict.back')}
  </a>
</p>

{#if loading}
  <p class="muted" role="status">{t('run.loading')}</p>
{:else if !model}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {failure ?? t('predict.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else}
  <header class="head">
    <h1>{t('predict.title')}</h1>
    <p class="muted meta">
      <IdBand kind="RUN" n={model.run_id} />
      {modelName(model.model_id)}
    </p>
    {#if isImage}
      <p class="muted">
        {t('images.predict.meta', {
          count: formatCount(model.classes?.length ?? 0, tag),
          size: model.img_size ?? '–'
        })}
      </p>
    {/if}
  </header>

  {#if isImage}
    <ImagePredictPanel {runId} {model} />
    {#if canEdit()}
      <ImageBatchPanel {runId} />
    {/if}
  {:else}
    <section aria-labelledby="h-needs">
      <h2 id="h-needs">{t('predict.needs')}</h2>
      <p class="muted measure">{t('predict.needs.help', { target: model.target })}</p>
      <ul class="chips">
        {#each model.features as feature (feature.name)}
          <li>{feature.name}</li>
        {/each}
      </ul>
    </section>

    {#if canEdit()}
      <form
        class="form"
        onsubmit={(event) => {
          event.preventDefault();
          void start();
        }}
      >
        <section aria-labelledby="h-data">
          <h2 id="h-data">{t('predict.dataset')}</h2>
          {#if options.length === 0}
            <p class="muted">{t('predict.dataset.none')}</p>
          {:else}
            <label class="field">
              <span class="sr-only">{t('predict.dataset')}</span>
              <select bind:value={datasetId} disabled={running}>
                <option value={null}>{t('predict.dataset.choose')}</option>
                {#each options as { dataset, missing } (dataset.id)}
                  <option value={dataset.id} disabled={missing.length > 0}>
                    {dataset.name} · {formatCount(dataset.latest?.rows, tag)}
                    {missing.length > 0
                      ? ` · ${t('predict.dataset.missing', { columns: missing.join(', ') })}`
                      : ''}
                  </option>
                {/each}
              </select>
            </label>
          {/if}
          <p class="muted measure">{t('predict.dataset.help')}</p>
          <p><a href={resolve('/datasets')}>{t('nav.datasets')}</a></p>
        </section>

        <section aria-labelledby="h-format">
          <h2 id="h-format">{t('predict.format')}</h2>
          <div class="choices">
            {#each ['csv', 'parquet'] as const as kind (kind)}
              <label class="choice">
                <input
                  type="radio"
                  name="format"
                  value={kind}
                  bind:group={format}
                  disabled={running}
                />
                <span>{t(`predict.format.${kind}`)}</span>
              </label>
            {/each}
          </div>
          {#if model.classes}
            <label class="choice">
              <input type="checkbox" bind:checked={probabilities} disabled={running} />
              <span>{t('predict.probabilities')}</span>
            </label>
          {/if}
        </section>

        {#if startError}
          <p class="problem" role="alert">
            <Icon name="alert" size={18} />
            {startError}
          </p>
        {/if}

        <div class="actions">
          <button type="submit" class="btn btn-primary" disabled={!canStart}>
            {starting ? t('predict.starting') : t('predict.start')}
          </button>
        </div>
      </form>
    {/if}

    {#if job}
      <section class="result" aria-live="polite" aria-labelledby="h-result">
        {#if running}
          <h2 id="h-result">{t('predict.running')}</h2>
          <ProgressBar value={percent(job)} label={t('predict.running')} />
          <div class="foot">
            <span class="muted">{job.stage ? stageLabel(job.stage) : ''}</span>
            {#if canEdit()}
              <button type="button" class="btn" onclick={cancel}>{t('jobs.cancel')}</button>
            {/if}
          </div>
        {:else if job.status === 'succeeded'}
          <h2 id="h-result">{t('predict.done', { rows: formatCount(rows, tag) })}</h2>
          <!-- A file from the API, not a page of this app. -->
          <!-- eslint-disable svelte/no-navigation-without-resolve -->
          <a class="btn btn-primary" href={predictionDownloadPath(job.id)} download>
            {t('predict.download')}
          </a>
          <!-- eslint-enable svelte/no-navigation-without-resolve -->
        {:else}
          <h2 id="h-result" class="bad">
            <Icon name="alert" size={18} />
            {t('predict.failed')}
          </h2>
          {#if job.error_code}
            <p>{messageFor({ code: job.error_code, params: {} })}</p>
          {/if}
        {/if}
      </section>
    {/if}
  {/if}

  <section aria-labelledby="h-model">
    <h2 id="h-model">{t('predict.model')}</h2>
    <p class="muted measure">
      {t('predict.model.help', { size: formatBytes(model.bytes, tag) })}
    </p>
    <!-- eslint-disable svelte/no-navigation-without-resolve -->
    <a class="btn" href={modelDownloadPath(model.run_id)} download>
      {t('predict.model.download')}
    </a>
    <!-- eslint-enable svelte/no-navigation-without-resolve -->
    {#if !isImage}
      <p class="muted measure api">
        {t('predict.api', { path: `POST /api/models/${model.run_id}/predict` })}
      </p>
    {/if}
  </section>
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
    margin-bottom: var(--s-4);
  }

  .meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    margin-top: var(--s-1);
  }

  section {
    max-width: 52rem;
    margin-bottom: var(--s-6);
  }

  section h2 {
    margin-bottom: var(--s-2);
  }

  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
    margin: var(--s-2) 0 0;
    padding: 0;
    list-style: none;
  }

  .chips li {
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-1);
    font-size: var(--fs-sm);
  }

  .field select {
    width: 100%;
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .choices {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-4);
    margin-bottom: var(--s-3);
  }

  .choice {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    cursor: pointer;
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

  .result {
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .result .btn,
  section .btn {
    text-decoration: none;
  }

  .foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-3);
    margin-top: var(--s-2);
  }

  .bad {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    color: var(--c-err);
  }

  .api {
    margin-top: var(--s-3);
  }

  .actions {
    margin-bottom: var(--s-5);
  }
</style>
