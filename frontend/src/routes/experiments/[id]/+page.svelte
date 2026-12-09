<script lang="ts">
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import { getExperiment, listRuns, type Experiment, type Run } from '#lib/api/training.js';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import StatusBadge from '#lib/components/StatusBadge.svelte';
  import { describeError } from '#lib/errors.js';
  import { formatCount, formatWhen } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { headline, isActive, modelName } from '#lib/training/models.js';

  const POLL_MS = 3000;
  const id = $derived(Number(page.params.id));
  const tag = $derived(localeTag());

  let experiment = $state<Experiment | null>(null);
  let runs = $state<Run[]>([]);
  let loading = $state(true);
  let failure = $state<string | null>(null);

  async function load() {
    try {
      const [found, list] = await Promise.all([getExperiment(id), listRuns(id)]);
      experiment = found;
      runs = list.items;
      failure = null;
    } catch (error) {
      failure = describeError(error);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    void id;
    loading = true;
    void load();
  });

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
  <h1>{experiment.name}</h1>
  <p class="muted meta">
    <a href={resolve('/datasets/[id]', { id: String(experiment.dataset_id) })}>
      <IdBand kind="DS" n={experiment.dataset_id} />
    </a>
    · {experiment.target} · {t('experiment.runs', { count: formatCount(runs.length, tag) })}
  </p>

  <div class="body">
    {#if runs.length === 0}
      <EmptyState
        icon="experiments"
        title={t('experiment.empty')}
        body={t('experiments.empty.body')}
      />
    {:else}
      <table class="table">
        <thead>
          <tr>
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

  .body {
    margin-top: var(--s-5);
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
