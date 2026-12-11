<script lang="ts">
  import { untrack } from 'svelte';
  import { resolve } from '$app/paths';
  import { projects } from '#lib/projects.svelte.js';
  import { listExperiments, type Experiment } from '#lib/api/training.js';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import { formatCount, formatWhen } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  let items = $state<Experiment[]>([]);
  let total = $state(0);
  let loading = $state(true);
  let loadFailed = $state(false);
  const tag = $derived(localeTag());

  async function load() {
    try {
      const result = await listExperiments(50, projects.current);
      items = result.items;
      total = result.total;
      loadFailed = false;
    } catch {
      loadFailed = true;
    } finally {
      loading = false;
    }
  }

  // load again whenever another project is picked
  $effect(() => {
    void projects.current;
    untrack(() => void load());
  });
</script>

<h1>{t('nav.experiments')}</h1>
{#if !loading && !loadFailed}
  <p class="muted">{t('experiments.total', { count: formatCount(total, tag) })}</p>
{/if}

<div class="body">
  {#if loading}
    <p class="muted" role="status">{t('experiments.loading')}</p>
  {:else if loadFailed}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {t('experiments.loadError')}
      <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
    </p>
  {:else if items.length === 0}
    <EmptyState
      icon="experiments"
      title={t('experiments.empty.title')}
      body={t('experiments.empty.body')}
    />
  {:else}
    <table class="table">
      <thead>
        <tr>
          <th>{t('col.name')}</th>
          <th>{t('experiments.col.dataset')}</th>
          <th>{t('experiments.col.target')}</th>
          <th class="num">{t('experiments.col.runs')}</th>
          <th>{t('experiments.col.created')}</th>
        </tr>
      </thead>
      <tbody>
        {#each items as experiment (experiment.id)}
          <tr>
            <td>
              <a
                href={resolve('/experiments/[id]', { id: String(experiment.id) })}
                aria-label={t('experiments.open', { name: experiment.name })}
              >
                {experiment.name}
              </a>
            </td>
            <td>
              <a href={resolve('/datasets/[id]', { id: String(experiment.dataset_id) })}>
                <IdBand kind="DS" n={experiment.dataset_id} />
              </a>
            </td>
            <td>{experiment.target}</td>
            <td class="num">{formatCount(experiment.run_count, tag)}</td>
            <td>{formatWhen(experiment.created_at, tag)}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}
</div>

<style>
  .muted {
    color: var(--c-text-muted);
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
