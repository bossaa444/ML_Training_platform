<script lang="ts">
  import { SvelteSet } from 'svelte/reactivity';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import {
    deleteExperiment,
    getExperiment,
    listRuns,
    type Experiment,
    type Run,
    type RunStatus
  } from '#lib/api/training.js';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import StatusBadge from '#lib/components/StatusBadge.svelte';
  import ConfirmDelete from '#lib/components/ConfirmDelete.svelte';
  import { describeError } from '#lib/errors.js';
  import { withQuery } from '#lib/explore/versions.js';
  import { formatCount, formatWhen } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import {
    bestFirstDescending,
    headline,
    isActive,
    MAX_COMPARE,
    MODEL_NAMES,
    modelName,
    SORTS
  } from '#lib/training/models.js';

  const POLL_MS = 3000;
  const STATUSES: RunStatus[] = ['queued', 'running', 'succeeded', 'failed', 'cancelled'];
  const id = $derived(Number(page.params.id));
  const tag = $derived(localeTag());

  let experiment = $state<Experiment | null>(null);
  let runs = $state<Run[]>([]);
  let total = $state(0);
  let loading = $state(true);
  let failure = $state<string | null>(null);
  let status = $state<RunStatus | ''>('');
  let model = $state('');
  let sort = $state<(typeof SORTS)[number]>('created');
  const chosen = new SvelteSet<number>();

  async function load() {
    try {
      const [found, list] = await Promise.all([
        getExperiment(id),
        listRuns(id, 50, {
          status: status || undefined,
          model: model || undefined,
          sort,
          desc: bestFirstDescending(sort)
        })
      ]);
      experiment = found;
      runs = list.items;
      total = list.total;
      failure = null;
    } catch (error) {
      failure = describeError(error);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    void [id, status, model, sort];
    void load();
  });

  async function remove() {
    try {
      await deleteExperiment(id);
      await goto(resolve('/experiments'));
    } catch (error) {
      failure = describeError(error);
    }
  }

  const anyActive = $derived(runs.some((r) => isActive(r.status)));

  $effect(() => {
    if (!anyActive) return;
    const poll = setInterval(() => {
      if (!document.hidden) void load();
    }, POLL_MS);
    return () => clearInterval(poll);
  });

  const score = (run: Run) => {
    const found = headline(run.task, run.metrics);
    return found
      ? `${t(`experiment.score.${found.name}`)} ${found.value.toLocaleString(tag, { maximumSignificantDigits: 4 })}`
      : '–';
  };

  function toggle(runId: number) {
    if (chosen.has(runId)) chosen.delete(runId);
    else if (chosen.size < MAX_COMPARE) chosen.add(runId);
  }

  const canCompare = $derived(chosen.size >= 2);
  const filtered = $derived(status !== '' || model !== '');
  const compareHref = $derived(
    withQuery(resolve('/experiments/[id]/compare', { id: String(id) }), {
      runs: [...chosen].sort((a, b) => a - b).join(',')
    })
  );
</script>

<p class="back">
  <a href={resolve('/experiments')}>
    <Icon name="chevron-left" size={16} />
    {t('experiment.back')}
  </a>
</p>

{#if loading}
  <p class="muted" role="status">{t('experiments.loading')}</p>
{:else if !experiment}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {failure ?? t('experiment.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else}
  {#if failure}
    <p class="problem" role="alert"><Icon name="alert" size={18} />{failure}</p>
  {/if}
  <h1>{experiment.name}</h1>
  <p class="muted meta">
    <a href={resolve('/datasets/[id]', { id: String(experiment.dataset_id) })}>
      <IdBand kind="DS" n={experiment.dataset_id} />
    </a>
    · {experiment.target} · {t('experiment.runs', {
      count: formatCount(total, tag)
    })}
  </p>

  <div class="tools">
    <label class="field">
      <span>{t('experiment.filter.status')}</span>
      <select bind:value={status}>
        <option value="">{t('experiment.filter.all')}</option>
        {#each STATUSES as s (s)}
          <option value={s}>{t(`jobs.status.${s}`)}</option>
        {/each}
      </select>
    </label>
    <label class="field">
      <span>{t('experiment.filter.model')}</span>
      <select bind:value={model}>
        <option value="">{t('experiment.filter.all')}</option>
        {#each Object.keys(MODEL_NAMES) as m (m)}
          <option value={m}>{modelName(m)}</option>
        {/each}
      </select>
    </label>
    <label class="field">
      <span>{t('experiment.sort')}</span>
      <select bind:value={sort}>
        {#each SORTS as s (s)}
          <option value={s}>
            {s === 'created'
              ? t('experiment.sort.created')
              : t('experiment.sort.best', { metric: t(`metric.${s}`) })}
          </option>
        {/each}
      </select>
    </label>
    <div class="compare">
      {#if canCompare}
        <!-- The path comes from resolve(); only a query string is added to it. -->
        <!-- eslint-disable svelte/no-navigation-without-resolve -->
        <a class="btn btn-primary" href={compareHref}>
          {t('experiment.compare', { count: chosen.size })}
        </a>
        <!-- eslint-enable svelte/no-navigation-without-resolve -->
      {:else}
        <span class="muted">{t('experiment.compare.hint')}</span>
      {/if}
    </div>
  </div>

  <div class="body">
    {#if runs.length === 0}
      <EmptyState
        icon="experiments"
        title={filtered ? t('experiment.none') : t('experiment.empty')}
        body={filtered ? '' : t('experiments.empty.body')}
      />
    {:else}
      <table class="table">
        <thead>
          <tr>
            <th class="pick"></th>
            <th>{t('experiment.col.run')}</th>
            <th>{t('experiment.col.model')}</th>
            <th>{t('experiment.col.status')}</th>
            <th class="num">{t('experiment.col.score')}</th>
            <th class="num">{t('experiment.col.rows')}</th>
            <th>{t('experiment.col.created')}</th>
          </tr>
        </thead>
        <tbody>
          {#each runs as run (run.id)}
            <tr>
              <td class="pick">
                <input
                  type="checkbox"
                  checked={chosen.has(run.id)}
                  disabled={run.status !== 'succeeded' ||
                    (!chosen.has(run.id) && chosen.size >= MAX_COMPARE)}
                  aria-label={t('experiment.select', {
                    name: `RUN-${String(run.id).padStart(3, '0')}`
                  })}
                  onchange={() => toggle(run.id)}
                />
              </td>
              <td>
                <a
                  href={resolve('/experiments/[id]/runs/[run]', {
                    id: String(run.experiment_id),
                    run: String(run.id)
                  })}
                >
                  <IdBand kind="RUN" n={run.id} />
                </a>
              </td>
              <td>{modelName(run.model_id)}</td>
              <td><StatusBadge status={run.status} /></td>
              <td class="num">{score(run)}</td>
              <td class="num">{formatCount(run.data_info?.rows_used, tag)}</td>
              <td>{formatWhen(run.created_at, tag)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </div>

  {#if canEdit()}
    <div class="danger-zone">
      <ConfirmDelete
        label={t('delete.experiment')}
        warning={t('delete.experiment.confirm', { name: experiment.name })}
        onconfirm={remove}
      />
    </div>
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

  .meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    margin-top: var(--s-1);
  }

  .tools {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: var(--s-4);
    margin-top: var(--s-5);
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
  }

  .field > span {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  select {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .compare {
    display: flex;
    align-items: center;
    min-height: 2.25rem;
    margin-left: auto;
  }

  .compare .btn {
    text-decoration: none;
  }

  .pick {
    width: 2.5rem;
  }

  .body {
    margin-top: var(--s-4);
  }

  .danger-zone {
    margin-top: var(--s-6);
  }

  .problem {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }
</style>
