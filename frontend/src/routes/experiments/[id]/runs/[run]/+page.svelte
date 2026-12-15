<script lang="ts">
  import { onMount } from 'svelte';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import { getDataset } from '#lib/api/datasets.js';
  import { cancelJob, followJob, type Job } from '#lib/api/jobs.js';
  import { goto } from '$app/navigation';
  import {
    deleteRun,
    getRun,
    imageDataInfo,
    isImageRun,
    type RunDetail
  } from '#lib/api/training.js';
  import ConfirmDelete from '#lib/components/ConfirmDelete.svelte';
  import ConfusionMatrix from '#lib/components/ConfusionMatrix.svelte';
  import HistoryChart from '#lib/components/HistoryChart.svelte';
  import Histogram from '#lib/components/Histogram.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import ImportanceBars from '#lib/components/ImportanceBars.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import RocChart from '#lib/components/RocChart.svelte';
  import ScatterPlot from '#lib/components/ScatterPlot.svelte';
  import StatusBadge from '#lib/components/StatusBadge.svelte';
  import { describeError, messageFor, stageLabel } from '#lib/errors.js';
  import { formatBytes, formatCount, formatWhen } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { durationParts, durationSeconds, percent } from '#lib/jobs-format.js';
  import { isActive, overfitGap } from '#lib/training/models.js';
  import { modelName } from '#lib/training/models.js';

  const POLL_MS = 2500;
  // the numbers that say most, in the order they are shown; the rest follow
  const FIRST: Record<string, string[]> = {
    classification: ['accuracy', 'balanced_accuracy', 'f1_macro', 'roc_auc'],
    regression: ['r2', 'rmse', 'mae', 'median_abs_error'],
    image_classification: [
      'accuracy',
      'balanced_accuracy',
      'f1_macro',
      'precision_macro',
      'recall_macro',
      'train_score'
    ]
  };

  const runId = $derived(Number(page.params.run));
  const experimentId = $derived(Number(page.params.id));
  const tag = $derived(localeTag());

  let run = $state<RunDetail | null>(null);
  let datasetName = $state<string | undefined>(undefined);
  let loading = $state(true);
  let loadFailed = $state<string | null>(null);
  let live = $state<Job | null>(null);
  let actionError = $state<string | null>(null);
  let cancelling = $state(false);
  let now = $state(Date.now());

  async function load() {
    try {
      const fresh = await getRun(runId);
      run = fresh;
      loadFailed = null;
      if (datasetName === undefined) {
        void getDataset(fresh.dataset_id)
          .then((d) => (datasetName = d.name))
          .catch(() => {});
      }
    } catch (error) {
      if (!run) loadFailed = describeError(error);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    void runId;
    run = null;
    live = null;
    loading = true;
    void load();
  });

  const active = $derived(run ? isActive(run.status) : false);
  const jobId = $derived(run?.job?.id ?? null);

  // while the run is not finished: follow its job for the log, and re-read the run now and then
  $effect(() => {
    if (!active || jobId === null) return;
    const stop = followJob(
      jobId,
      (job) => (live = job),
      () => void load()
    );
    const poll = setInterval(() => {
      now = Date.now();
      if (!document.hidden) void load();
    }, POLL_MS);
    return () => {
      stop();
      clearInterval(poll);
    };
  });

  onMount(() => {
    const tick = setInterval(() => (now = Date.now()), 1000);
    return () => clearInterval(tick);
  });

  async function remove() {
    actionError = null;
    try {
      await deleteRun(runId);
      await goto(resolve('/experiments/[id]', { id: String(experimentId) }));
    } catch (error) {
      actionError = describeError(error);
    }
  }

  async function cancel() {
    if (jobId === null) return;
    cancelling = true;
    actionError = null;
    try {
      await cancelJob(jobId);
    } catch (error) {
      actionError = describeError(error);
      cancelling = false;
    }
  }

  const progress = $derived(
    live
      ? percent(live)
      : percent({
          progress: run?.job?.progress ?? 0,
          status: run?.job?.status === 'queued' ? 'queued' : 'running'
        })
  );
  const stage = $derived(live?.stage ?? run?.job?.stage ?? null);
  const queued = $derived((live?.status ?? run?.job?.status ?? run?.status) === 'queued');

  const duration = $derived.by(() => {
    if (!run) return null;
    const seconds = durationSeconds(run, now);
    if (seconds === null) return null;
    const parts = durationParts(seconds);
    return t(parts.key, parts.params);
  });

  const metrics = $derived.by(() => {
    if (!run?.metrics) return [];
    const first = FIRST[run.task] ?? [];
    const names = Object.keys(run.metrics);
    const ordered = [
      ...first.filter((n) => names.includes(n)),
      ...names.filter((n) => !first.includes(n))
    ];
    return ordered.map((name) => ({ name, value: (run?.metrics as Record<string, number>)[name] }));
  });

  const gap = $derived(run ? overfitGap(run.metrics, run.task) : null);
  const report = $derived(run?.report ?? null);
  const images = $derived(run ? imageDataInfo(run) : null);
  // the table description; an image run has its own, shown as `images`
  const info = $derived(run && !isImageRun(run) ? run.data_info : null);
  const timings = $derived(info?.timings ?? {});
  const model = $derived(run?.model_info ?? null);
  const paramEntries = $derived(Object.entries(model?.params ?? run?.params ?? {}));

  const number = (value: number) =>
    Number.isFinite(value) ? value.toLocaleString(tag, { maximumSignificantDigits: 4 }) : '–';
  const share = (value: number) => `${Math.round(value * 100)}%`;
  const seconds = (value: number) =>
    `${value.toLocaleString(tag, { maximumFractionDigits: value < 10 ? 1 : 0 })} s`;
  const shown = (value: unknown) =>
    Array.isArray(value) ? value.join(', ') : value === null ? '–' : String(value);
</script>

<p class="back">
  <a href={resolve('/experiments/[id]', { id: String(experimentId) })}>
    <Icon name="chevron-left" size={16} />
    {t('run.back')}
  </a>
</p>

{#if loading}
  <p class="muted" role="status">{t('run.loading')}</p>
{:else if !run}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {loadFailed ?? t('run.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else}
  <header class="head">
    <div class="title">
      <h1>{modelName(run.model_id)}</h1>
      <IdBand kind="RUN" n={run.id} />
      <StatusBadge status={run.status} {cancelling} />
      {#if run.status === 'succeeded'}
        <a
          class="btn use"
          href={resolve('/experiments/[id]/runs/[run]/predict', {
            id: String(run.experiment_id),
            run: String(run.id)
          })}
        >
          {t('run.use')}
        </a>
      {/if}
    </div>
    <dl class="facts">
      <div>
        <dt>{t('run.fact.dataset')}</dt>
        <dd>
          <a href={resolve('/datasets/[id]', { id: String(run.dataset_id) })}>
            <IdBand kind="DS" n={run.dataset_id} name={datasetName} />
          </a>
          · v{run.dataset_version}
        </dd>
      </div>
      <div>
        <dt>{t('run.fact.target')}</dt>
        <dd>
          {#if isImageRun(run)}{t(`train.task.${run.task}`)}{:else}{run.target} ({t(
              `train.task.${run.task}`
            )}){/if}
        </dd>
      </div>
      {#if run.created_by}
        <div>
          <dt>{t('run.fact.by')}</dt>
          <dd>{run.created_by}</dd>
        </div>
      {/if}
      {#if run.started_at}
        <div>
          <dt>{t('run.fact.started')}</dt>
          <dd>{formatWhen(run.started_at, tag)}</dd>
        </div>
      {/if}
      {#if duration}
        <div>
          <dt>{t('run.fact.duration')}</dt>
          <dd>{duration}</dd>
        </div>
      {/if}
    </dl>
  </header>

  {#if actionError}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {actionError}
    </p>
  {/if}

  {#if active}
    <section class="live" aria-labelledby="h-live">
      <h2 id="h-live">{queued ? t('run.queued') : t('run.running')}</h2>
      <ProgressBar value={queued ? 0 : progress} label={t('run.running')} />
      <div class="live-foot">
        <span class="muted">{stage ? stageLabel(stage) : ''}</span>
        {#if canEdit()}
          <button type="button" class="btn" onclick={cancel} disabled={cancelling}>
            {cancelling ? t('jobs.cancelling') : t('jobs.cancel')}
          </button>
        {/if}
      </div>
      <h3>{t('run.log')}</h3>
      <!-- a scrolling log must be reachable with the keyboard -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <pre class="log" tabindex="0">{live?.log || t('run.log.empty')}</pre>
    </section>
  {:else if run.status === 'failed'}
    <section class="problem block" role="alert">
      <p class="lead">
        <Icon name="alert" size={18} />
        {t('run.failed')}
      </p>
      {#if run.error_code}
        <p>{messageFor({ code: run.error_code, params: run.error_params })}</p>
      {/if}
      {#if run.error_detail}
        <details>
          <summary>{t('run.detail')}</summary>
          <pre class="log">{run.error_detail}</pre>
        </details>
      {/if}
      <a class="btn" href={resolve('/datasets/[id]/train', { id: String(run.dataset_id) })}>
        {t('run.again')}
      </a>
    </section>
  {:else if run.status === 'cancelled'}
    <p class="notice">
      <Icon name="stop" size={18} />
      {t('run.cancelled')}
      <a class="btn" href={resolve('/datasets/[id]/train', { id: String(run.dataset_id) })}>
        {t('run.again')}
      </a>
    </p>
  {:else if run.status === 'succeeded'}
    <section aria-labelledby="h-results">
      <h2 id="h-results">{t('run.section.results')}</h2>
      <ul class="tiles">
        {#each metrics as metric, i (metric.name)}
          <li class:first={i === 0}>
            <span class="label">{t(`metric.${metric.name}`)}</span>
            <span class="value">{number(metric.value)}</span>
          </li>
        {/each}
      </ul>
      {#if gap !== null && gap > 0.1 && run.metrics}
        <p class="warn">
          <Icon name="alert" size={16} />
          {t('run.overfit', {
            train: number(run.metrics.train_score),
            test: number(run.metrics[run.task === 'regression' ? 'r2' : 'accuracy'])
          })}
        </p>
      {/if}

      <div class="charts">
        {#if report?.history?.length}
          <figure class="chart wide">
            <h3>{t('run.images.history.title')}</h3>
            <p class="muted measure">{t('run.images.history.help')}</p>
            <HistoryChart history={report.history} bestEpoch={images?.best_epoch ?? null} />
          </figure>
        {/if}
        {#if report?.confusion_matrix}
          <figure class="chart wide">
            <h3>{t('result.confusion.title')}</h3>
            <p class="muted measure">{t('result.confusion.help')}</p>
            <ConfusionMatrix
              labels={report.confusion_matrix.labels}
              matrix={report.confusion_matrix.matrix}
            />
          </figure>
        {/if}
        {#if report?.per_class?.length}
          <div class="chart wide">
            <h3>{t('result.perClass')}</h3>
            <div class="scroll">
              <table class="table">
                <thead>
                  <tr>
                    <th>{t('result.class')}</th>
                    <th class="num">{t('result.precision')}</th>
                    <th class="num">{t('result.recall')}</th>
                    <th class="num">{t('result.f1')}</th>
                    <th class="num">{t('result.support')}</th>
                  </tr>
                </thead>
                <tbody>
                  {#each report.per_class as row (row.label)}
                    <tr>
                      <td>{row.label}</td>
                      <td class="num">{number(row.precision)}</td>
                      <td class="num">{number(row.recall)}</td>
                      <td class="num">{number(row.f1)}</td>
                      <td class="num">{formatCount(row.support, tag)}</td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          </div>
        {/if}
        {#if report?.roc?.curves.length}
          <figure class="chart">
            <h3>{t('result.roc.title')}</h3>
            <p class="muted measure">{t('result.roc.help')}</p>
            <RocChart curves={report.roc.curves} />
          </figure>
        {/if}
        {#if report?.residuals}
          <figure class="chart">
            <h3>{t('result.scatter.title')}</h3>
            <p class="muted measure">{t('result.scatter.help')}</p>
            <ScatterPlot actual={report.residuals.actual} predicted={report.residuals.predicted} />
          </figure>
          <figure class="chart">
            <h3>{t('result.residual.title')}</h3>
            <p class="muted measure">{t('result.residual.help')}</p>
            <Histogram
              histogram={report.residuals.histogram}
              label={t('result.residual.alt')}
              height={120}
            />
            <p class="muted">
              {t('result.residual.stats', {
                mean: number(report.residuals.mean),
                std: number(report.residuals.std)
              })}
            </p>
          </figure>
        {/if}
        {#if report?.importance?.items.length}
          <figure class="chart wide">
            <h3>{t('result.importance.title')}</h3>
            <p class="muted measure">
              {t(`result.importance.${report.importance.method}`)}
            </p>
            <ImportanceBars items={report.importance.items} />
          </figure>
        {/if}
      </div>
    </section>
  {/if}

  {#if images}
    <section aria-labelledby="h-data">
      <h2 id="h-data">{t('run.section.data')}</h2>
      <ul class="plain">
        <li>
          {t('run.images.data', {
            total: formatCount(images.images_total, tag),
            train: formatCount(images.images_train, tag),
            val: formatCount(images.images_val, tag),
            test: formatCount(images.images_test, tag)
          })}
        </li>
        <li>{t('run.images.imgSize', { size: images.img_size })}</li>
        <li>
          {t('run.images.bestEpoch', { epoch: images.best_epoch, total: images.epochs_run })}
        </li>
      </ul>
      <h3>{t('run.images.classes')}</h3>
      <ul class="plain classes">
        {#each images.classes as item (item.label)}
          <li><strong>{item.label}</strong> · {formatCount(item.count, tag)}</li>
        {/each}
      </ul>
    </section>
  {:else if info}
    <section aria-labelledby="h-data">
      <h2 id="h-data">{t('run.section.data')}</h2>
      <ul class="plain">
        <li>
          {t('run.data.rows', {
            used: formatCount(info.rows_used, tag),
            total: formatCount(info.rows_total, tag),
            train: formatCount(info.rows_train, tag),
            test: formatCount(info.rows_test, tag)
          })}
        </li>
        {#if info.rows_without_target > 0}
          <li>{t('run.data.noTarget', { count: formatCount(info.rows_without_target, tag) })}</li>
        {/if}
        {#if info.sampled && info.sample_fraction}
          <li class="warn-text">
            <Icon name="alert" size={16} />
            {t('run.data.sampled', { percent: share(info.sample_fraction) })}
          </li>
        {/if}
        {#if run.task === 'classification' && info.stratified_split !== null}
          <li>{info.stratified_split ? t('run.data.stratified') : t('run.data.notStratified')}</li>
        {/if}
        <li>{t('run.data.features', { count: formatCount(info.features_used.length, tag) })}</li>
      </ul>
      {#if info.features_dropped.length > 0}
        <h3>{t('run.data.dropped')}</h3>
        <ul class="plain">
          {#each info.features_dropped as gone (gone.name)}
            <li><strong>{gone.name}</strong> · {t(`run.drop.${gone.reason}`)}</li>
          {/each}
        </ul>
      {/if}
    </section>
  {/if}

  <section aria-labelledby="h-model">
    <h2 id="h-model">{t('run.section.model')}</h2>
    <dl class="facts stacked">
      <div>
        <dt>{t('run.testSize')}</dt>
        <dd>{share(run.test_size)}</dd>
      </div>
      <div>
        <dt>{t('run.seed')}</dt>
        <dd>{run.seed}</dd>
      </div>
      {#if model}
        <div>
          <dt>{t('run.device')}</dt>
          <dd>{t(`run.device.${model.device}`)}</dd>
        </div>
        <div>
          <dt>{t('run.modelSize')}</dt>
          <dd>{formatBytes(model.bytes, tag)}</dd>
        </div>
        {#if model.file}
          <div>
            <dt>{t('run.images.file')}</dt>
            <dd class="mono">{model.file}</dd>
          </div>
        {/if}
        {#if model.sha256}
          <div>
            <dt>{t('run.images.sha256')}</dt>
            <dd class="mono">{model.sha256}</dd>
          </div>
        {/if}
      {/if}
    </dl>
    {#if model?.gpu_fallback}
      <p class="warn">
        <Icon name="alert" size={16} />
        {isImageRun(run) ? t('run.images.gpuFallback') : t('run.gpuFallback')}
      </p>
    {/if}

    <h3>{t('run.params')}</h3>
    {#if paramEntries.length === 0}
      <p class="muted">{t('run.params.none')}</p>
    {:else}
      <dl class="facts stacked">
        {#each paramEntries as [name, value] (name)}
          <div>
            <dt>{name}</dt>
            <dd>{shown(value)}</dd>
          </div>
        {/each}
      </dl>
    {/if}

    {#if info && Object.keys(timings).length > 0}
      <h3>{t('run.time')}</h3>
      <dl class="facts stacked">
        {#each ['total', 'load', 'fit', 'evaluate'] as key (key)}
          {#if typeof info.timings[key] === 'number'}
            <div>
              <dt>{t(`run.time.${key}`)}</dt>
              <dd>{seconds(info.timings[key])}</dd>
            </div>
          {/if}
        {/each}
      </dl>
    {/if}

    {#if !active && canEdit()}
      <div class="danger-zone">
        <ConfirmDelete
          label={t('delete.run')}
          warning={t('delete.run.confirm')}
          onconfirm={remove}
        />
      </div>
    {/if}

    {#if model && Object.keys(model.versions).length > 0}
      <h3>{t('run.versions')}</h3>
      <dl class="facts stacked">
        {#each Object.entries(model.versions) as [name, version] (name)}
          <div>
            <dt>{name}</dt>
            <dd>{version}</dd>
          </div>
        {/each}
      </dl>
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
    margin-bottom: var(--s-5);
  }

  .title {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-3);
  }

  .danger-zone {
    margin-top: var(--s-5);
  }

  .use {
    margin-left: auto;
    text-decoration: none;
  }

  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2) var(--s-6);
    margin: var(--s-3) 0 0;
  }

  .facts dt {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  .facts dd {
    margin: 0;
  }

  .facts.stacked {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
    margin-bottom: var(--s-3);
  }

  section {
    margin-bottom: var(--s-6);
  }

  section h2 {
    margin-bottom: var(--s-3);
  }

  h3 {
    margin: var(--s-4) 0 var(--s-2);
    font-size: var(--fs-sm);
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

  .problem.block {
    flex-direction: column;
    align-items: flex-start;
  }

  .problem .lead {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    font-weight: 600;
  }

  .notice {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-3);
    margin-bottom: var(--s-4);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .live {
    max-width: 52rem;
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .live-foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-3);
    margin-top: var(--s-2);
  }

  .log {
    max-height: 18rem;
    margin: 0;
    padding: var(--s-3);
    overflow: auto;
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--fs-xs);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  .tiles {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr));
    gap: var(--s-3);
    margin: 0 0 var(--s-4);
    padding: 0;
    list-style: none;
  }

  .tiles li {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    padding: var(--s-3);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .tiles li.first {
    border-color: var(--c-select);
  }

  .tiles .label {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  .tiles .value {
    font-size: var(--fs-xl, 1.5rem);
    font-variant-numeric: tabular-nums;
    font-weight: 600;
  }

  .warn,
  .warn-text {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    color: var(--c-warn);
  }

  .warn {
    max-width: 52rem;
    margin: var(--s-3) 0;
  }

  .charts {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
    gap: var(--s-5);
    margin-top: var(--s-5);
  }

  .chart {
    min-width: 0;
    margin: 0;
  }

  .chart.wide {
    grid-column: 1 / -1;
  }

  .chart h3 {
    margin-top: 0;
  }

  .scroll {
    overflow-x: auto;
  }

  .mono {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--fs-xs);
    overflow-wrap: anywhere;
  }

  .plain.classes {
    flex-flow: row wrap;
    gap: var(--s-1) var(--s-5);
  }

  .plain {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }
</style>
