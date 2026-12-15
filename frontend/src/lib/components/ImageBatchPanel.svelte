<script lang="ts">
  import { onDestroy } from 'svelte';
  import { resolve } from '$app/paths';
  import { datasetKind, listDatasets, type Dataset } from '#lib/api/datasets.js';
  import { cancelJob, followJob, type Job } from '#lib/api/jobs.js';
  import {
    predictionDownloadPath,
    startImagePrediction,
    type OutputFormat
  } from '#lib/api/serving.js';
  import Icon from '#lib/components/Icon.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import { describeError, messageFor, stageLabel } from '#lib/errors.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { percent } from '#lib/jobs-format.js';
  import { projects } from '#lib/projects.svelte.js';

  let { runId }: { runId: number } = $props();

  const tag = $derived(localeTag());

  let datasets = $state<Dataset[]>([]);
  let loading = $state(true);
  let loadError = $state<string | null>(null);

  let datasetId = $state<number | null>(null);
  let format = $state<OutputFormat>('csv');
  let starting = $state(false);
  let startError = $state<string | null>(null);
  let job = $state<Job | null>(null);
  let stop: (() => void) | null = null;

  async function load() {
    loading = true;
    loadError = null;
    try {
      const list = await listDatasets(200, 0, projects.current);
      datasets = list.items.filter(
        (d) => datasetKind(d) === 'image' && d.latest?.status === 'ready'
      );
    } catch (error) {
      loadError = describeError(error);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    void projects.current;
    void load();
  });

  onDestroy(() => stop?.());

  const chosen = $derived(datasets.find((d) => d.id === datasetId) ?? null);
  const running = $derived(job !== null && (job.status === 'queued' || job.status === 'running'));
  const canStart = $derived(chosen !== null && !starting && !running);
  const rows = $derived(typeof job?.result?.rows === 'number' ? job.result.rows : 0);

  async function start() {
    if (!chosen) return;
    starting = true;
    startError = null;
    job = null;
    try {
      const created = await startImagePrediction(runId, {
        dataset_id: chosen.id,
        version: chosen.latest?.version,
        format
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
</script>

<form
  class="form"
  aria-labelledby="h-batch"
  onsubmit={(event) => {
    event.preventDefault();
    void start();
  }}
>
  <h2 id="h-batch">{t('images.predict.batch.title')}</h2>
  <p class="muted measure">{t('images.predict.batch.help')}</p>

  {#if loading}
    <p class="muted" role="status">{t('run.loading')}</p>
  {:else if loadError}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {loadError}
      <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
    </p>
  {:else if datasets.length === 0}
    <p class="muted">{t('images.predict.batch.none')}</p>
    <p><a href={resolve('/datasets')}>{t('nav.datasets')}</a></p>
  {:else}
    <label class="field">
      <span class="label">{t('images.predict.batch.dataset')}</span>
      <select bind:value={datasetId} disabled={running}>
        <option value={null}>{t('images.predict.batch.choose')}</option>
        {#each datasets as dataset (dataset.id)}
          <option value={dataset.id}>
            {dataset.name} · {formatCount(dataset.latest?.rows, tag)}
          </option>
        {/each}
      </select>
    </label>

    <fieldset class="choices">
      <legend>{t('images.predict.batch.format')}</legend>
      {#each ['csv', 'parquet'] as const as kind (kind)}
        <label class="choice">
          <input
            type="radio"
            name="image-format"
            value={kind}
            bind:group={format}
            disabled={running}
          />
          <span>{t(`predict.format.${kind}`)}</span>
        </label>
      {/each}
    </fieldset>

    <p class="muted measure">{t('images.predict.batch.columns')}</p>

    {#if startError}
      <p class="problem" role="alert">
        <Icon name="alert" size={18} />
        {startError}
      </p>
    {/if}

    <div class="actions">
      <button type="submit" class="btn btn-primary" disabled={!canStart}>
        {starting ? t('images.predict.batch.starting') : t('images.predict.batch.start')}
      </button>
    </div>
  {/if}
</form>

{#if job}
  <section class="result" aria-live="polite" aria-labelledby="h-batch-result">
    {#if running}
      <h2 id="h-batch-result">{t('images.predict.batch.running')}</h2>
      <ProgressBar value={percent(job)} label={t('images.predict.batch.running')} />
      <div class="foot">
        <span class="muted">{job.stage ? stageLabel(job.stage) : ''}</span>
        <button type="button" class="btn" onclick={cancel}>{t('jobs.cancel')}</button>
      </div>
    {:else if job.status === 'succeeded'}
      <h2 id="h-batch-result">
        {t('images.predict.batch.done', { rows: formatCount(rows, tag) })}
      </h2>
      <!-- A file from the API, not a page of this app. -->
      <!-- eslint-disable svelte/no-navigation-without-resolve -->
      <a class="btn btn-primary" href={predictionDownloadPath(job.id)} download>
        {t('images.predict.batch.download')}
      </a>
      <!-- eslint-enable svelte/no-navigation-without-resolve -->
    {:else}
      <h2 id="h-batch-result" class="bad">
        <Icon name="alert" size={18} />
        {t('predict.failed')}
      </h2>
      {#if job.error_code}
        <p>{messageFor({ code: job.error_code, params: {} })}</p>
      {/if}
    {/if}
  </section>
{/if}

<style>
  .form,
  .result {
    max-width: 52rem;
    margin-bottom: var(--s-6);
  }

  h2 {
    margin-bottom: var(--s-2);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .field {
    display: block;
    margin-bottom: var(--s-3);
  }

  .label,
  legend {
    display: block;
    margin-bottom: var(--s-1);
    font-weight: 600;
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
    margin: 0 0 var(--s-3);
    padding: 0;
    border: 0;
  }

  .choices legend {
    width: 100%;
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

  .result .btn {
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
</style>
