<script lang="ts">
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import { getRun, imageDataInfo, isImageRun, type RunDetail } from '#lib/api/training.js';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import { describeError } from '#lib/errors.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { bestIndex, LOWER_IS_BETTER, modelName, parseRunIds } from '#lib/training/models.js';

  // the scores shown first for each kind of problem; any others the runs have follow
  const FIRST: Record<string, string[]> = {
    classification: ['accuracy', 'balanced_accuracy', 'f1_macro', 'roc_auc', 'log_loss'],
    regression: ['r2', 'rmse', 'mae', 'median_abs_error'],
    image_classification: [
      'accuracy',
      'balanced_accuracy',
      'f1_macro',
      'precision_macro',
      'recall_macro'
    ]
  };

  const tag = $derived(localeTag());
  const experimentId = $derived(Number(page.params.id));
  const ids = $derived(parseRunIds(page.url.searchParams.get('runs')));

  let runs = $state<RunDetail[]>([]);
  let loading = $state(true);
  let failure = $state<string | null>(null);

  async function load(wanted: number[]) {
    loading = true;
    failure = null;
    try {
      runs = await Promise.all(wanted.map((n) => getRun(n)));
    } catch (error) {
      failure = describeError(error);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    const wanted = ids;
    if (wanted.length < 2) {
      loading = false;
      runs = [];
      return;
    }
    void load(wanted);
  });

  const sameTask = $derived(runs.length > 0 && runs.every((r) => r.task === runs[0].task));

  const number = (value: number | undefined) =>
    typeof value === 'number' && Number.isFinite(value)
      ? value.toLocaleString(tag, { maximumSignificantDigits: 4 })
      : '–';

  const metricNames = $derived.by(() => {
    if (!sameTask) return [];
    const all = runs
      .flatMap((r) => Object.keys(r.metrics ?? {}))
      .filter((n) => n !== 'train_score');
    const have = all.filter((n, i) => all.indexOf(n) === i);
    const first = (FIRST[runs[0].task] ?? []).filter((n) => have.includes(n));
    return [...first, ...have.filter((n) => !first.includes(n)).sort()];
  });

  const scoreRows = $derived(
    metricNames.map((name) => {
      const values = runs.map((r) => r.metrics?.[name]);
      return {
        name,
        cells: values.map((v) => number(v)),
        best: bestIndex(values, LOWER_IS_BETTER.has(name))
      };
    })
  );

  type Row = { key: string; label: string; cells: string[]; differs: boolean };

  const row = (key: string, label: string, cells: string[]): Row => ({
    key,
    label,
    cells,
    differs: cells.some((cell) => cell !== cells[0])
  });

  const shown = (value: unknown) =>
    value === undefined
      ? t('compare.missing')
      : Array.isArray(value)
        ? value.join(', ')
        : String(value);

  const settingRows = $derived<Row[]>([
    row(
      'model',
      t('compare.row.model'),
      runs.map((r) => modelName(r.model_id))
    ),
    row(
      'version',
      t('compare.row.version'),
      runs.map((r) => `v${r.dataset_version}`)
    ),
    ...(runs.every(isImageRun)
      ? [
          row(
            'images',
            t('compare.row.images'),
            runs.map((r) => formatCount(imageDataInfo(r)?.images_total, tag))
          ),
          row(
            'epochs',
            t('compare.row.epochs'),
            runs.map((r) => formatCount(imageDataInfo(r)?.epochs_run, tag))
          ),
          row(
            'bestEpoch',
            t('compare.row.bestEpoch'),
            runs.map((r) => formatCount(imageDataInfo(r)?.best_epoch, tag))
          )
        ]
      : [
          row(
            'rows',
            t('compare.row.rows'),
            runs.map((r) =>
              formatCount(isImageRun(r) ? undefined : (r.data_info?.rows_used ?? undefined), tag)
            )
          ),
          row(
            'features',
            t('compare.row.features'),
            runs.map((r) =>
              isImageRun(r)
                ? '–'
                : formatCount(r.data_info?.features_used.length ?? r.features.length, tag)
            )
          )
        ]),
    row(
      'test',
      t('compare.row.testSize'),
      runs.map((r) => `${Math.round(r.test_size * 100)}%`)
    ),
    row(
      'seed',
      t('compare.row.seed'),
      runs.map((r) => String(r.seed))
    ),
    row(
      'device',
      t('compare.row.device'),
      runs.map((r) => (r.model_info ? t(`run.device.${r.model_info.device}`) : '–'))
    ),
    row(
      'time',
      t('compare.row.time'),
      runs.map((r) => {
        const total = isImageRun(r) ? undefined : r.data_info?.timings?.total;
        return typeof total === 'number'
          ? `${total.toLocaleString(tag, { maximumFractionDigits: 1 })} s`
          : '–';
      })
    )
  ]);

  const paramRows = $derived<Row[]>(
    runs
      .flatMap((r) => Object.keys(r.model_info?.params ?? r.params))
      .filter((name, i, all) => all.indexOf(name) === i)
      .sort()
      .map((name) =>
        row(
          `param-${name}`,
          name,
          runs.map((r) => shown((r.model_info?.params ?? r.params)[name]))
        )
      )
  );
</script>

<p class="back">
  <a href={resolve('/experiments/[id]', { id: String(experimentId) })}>
    <Icon name="chevron-left" size={16} />
    {t('run.back')}
  </a>
</p>

<h1>{t('compare.title')}</h1>

{#if ids.length < 2}
  <p class="muted" role="status">{t('compare.empty')}</p>
{:else if loading}
  <p class="muted" role="status">{t('experiments.loading')}</p>
{:else if failure}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {failure}
  </p>
{:else}
  {#snippet head()}
    <tr>
      <th scope="col"></th>
      {#each runs as run (run.id)}
        <th scope="col">
          <a
            href={resolve('/experiments/[id]/runs/[run]', {
              id: String(run.experiment_id),
              run: String(run.id)
            })}
          >
            <IdBand kind="RUN" n={run.id} />
          </a>
          <span class="model">{modelName(run.model_id)}</span>
        </th>
      {/each}
    </tr>
  {/snippet}

  {#if !sameTask}
    <p class="warn">
      <Icon name="alert" size={16} />
      {t('compare.mixed')}
    </p>
  {:else}
    <section aria-labelledby="h-scores">
      <h2 id="h-scores">{t('compare.scores')}</h2>
      <div class="scroll">
        <table class="table grid">
          <thead>{@render head()}</thead>
          <tbody>
            {#each scoreRows as score (score.name)}
              <tr>
                <th scope="row">{t(`metric.${score.name}`)}</th>
                {#each score.cells as cell, i (i)}
                  <td class:best={score.best === i}>
                    {cell}
                    {#if score.best === i}<span class="tag">{t('compare.best')}</span>{/if}
                  </td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </section>
  {/if}

  <section aria-labelledby="h-settings">
    <h2 id="h-settings">{t('compare.settings')}</h2>
    <p class="muted legend">{t('compare.legend')}</p>
    <div class="scroll">
      <table class="table grid">
        <thead>{@render head()}</thead>
        <tbody>
          {#each settingRows as setting (setting.key)}
            <tr>
              <th scope="row">
                {#if setting.differs}<span class="differs" title={t('compare.differs')}>
                    ≠
                  </span>{/if}
                {setting.label}
              </th>
              {#each setting.cells as cell, i (i)}<td>{cell}</td>{/each}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  </section>

  {#if paramRows.length > 0}
    <section aria-labelledby="h-params">
      <h2 id="h-params">{t('compare.params')}</h2>
      <div class="scroll">
        <table class="table grid">
          <thead>{@render head()}</thead>
          <tbody>
            {#each paramRows as param (param.key)}
              <tr>
                <th scope="row">
                  {#if param.differs}<span class="differs" title={t('compare.differs')}>
                      ≠
                    </span>{/if}
                  {param.label}
                </th>
                {#each param.cells as cell, i (i)}<td>{cell}</td>{/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </section>
  {/if}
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

  .legend {
    margin-bottom: var(--s-2);
  }

  section {
    margin-top: var(--s-5);
  }

  section h2 {
    margin-bottom: var(--s-2);
  }

  .scroll {
    overflow-x: auto;
  }

  .grid th[scope='row'] {
    font-weight: 600;
    text-align: left;
    white-space: nowrap;
  }

  .grid thead th {
    vertical-align: bottom;
  }

  .model {
    display: block;
    margin-top: var(--s-1);
    font-weight: 600;
  }

  td.best {
    font-weight: 700;
  }

  .tag {
    margin-left: var(--s-2);
    padding: 0 var(--s-2);
    border: 1px solid var(--c-ok);
    border-radius: var(--r-1);
    color: var(--c-ok);
    font-size: var(--fs-xs);
    font-weight: 500;
  }

  .differs {
    display: inline-block;
    margin-right: var(--s-1);
    color: var(--c-warn);
  }

  .warn {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    color: var(--c-warn);
  }

  .problem {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }
</style>
