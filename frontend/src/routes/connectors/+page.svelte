<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { projects } from '#lib/projects.svelte.js';
  import { SvelteMap, SvelteSet } from 'svelte/reactivity';
  import { resolve } from '$app/paths';
  import {
    deleteConnector,
    fetchConnector,
    listConnectors,
    listServerFiles,
    testConnector,
    type Connector,
    type Preview,
    type ServerFile
  } from '#lib/api/connectors.js';
  import ConnectorForm from '#lib/components/ConnectorForm.svelte';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import { describeSource } from '#lib/connectors/form.js';
  import { describeError } from '#lib/errors.js';
  import { formatCount, formatWhen } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  let items = $state<Connector[]>([]);
  let total = $state(0);
  let files = $state<ServerFile[]>([]);
  let loading = $state(true);
  let loadFailed = $state(false);
  let adding = $state(false);
  let confirming = $state<number | null>(null);
  const busy = new SvelteSet<number>();
  const previews = new SvelteMap<number, Preview>();
  const problems = new SvelteMap<number, string>();
  const started = new SvelteMap<number, { dataset_id: number; version: number }>();
  const tag = $derived(localeTag());

  async function load() {
    try {
      const result = await listConnectors(projects.current);
      items = result.items;
      total = result.total;
      loadFailed = false;
    } catch (error) {
      loadFailed = true;
      problems.set(0, describeError(error));
    } finally {
      loading = false;
    }
  }

  // load again whenever another project is picked
  $effect(() => {
    void projects.current;
    untrack(() => void load());
  });

  onMount(() => {
    void listServerFiles()
      .then((list) => (files = list))
      .catch(() => {});
  });

  async function test(connector: Connector) {
    busy.add(connector.id);
    problems.delete(connector.id);
    previews.delete(connector.id);
    try {
      previews.set(connector.id, await testConnector(connector.id));
    } catch (error) {
      problems.set(connector.id, describeError(error));
    } finally {
      busy.delete(connector.id);
    }
  }

  async function fetchData(connector: Connector) {
    busy.add(connector.id);
    problems.delete(connector.id);
    try {
      started.set(connector.id, await fetchConnector(connector.id));
      void load();
    } catch (error) {
      problems.set(connector.id, describeError(error));
    } finally {
      busy.delete(connector.id);
    }
  }

  async function remove(connector: Connector) {
    confirming = null;
    try {
      await deleteConnector(connector.id);
      await load();
    } catch (error) {
      problems.set(connector.id, describeError(error));
    }
  }

  function saved() {
    adding = false;
    void load();
  }

  const cell = (value: unknown) => (value === null || value === undefined ? '–' : String(value));
</script>

<div class="head">
  <div>
    <h1>{t('nav.connectors')}</h1>
    {#if !loading && !loadFailed}
      <p class="muted">{t('connectors.total', { count: formatCount(total, tag) })}</p>
    {/if}
  </div>
  {#if !adding && canEdit()}
    <button type="button" class="btn btn-primary" onclick={() => (adding = true)}>
      <Icon name="plus" size={18} />
      {t('connectors.new')}
    </button>
  {/if}
</div>

{#if adding && canEdit()}
  <ConnectorForm {files} onsaved={saved} oncancel={() => (adding = false)} />
{/if}

{#if loading}
  <p class="muted" role="status">{t('connectors.loading')}</p>
{:else if loadFailed}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {problems.get(0) ?? t('connectors.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else if items.length === 0 && !adding}
  <EmptyState
    icon="connectors"
    title={t('connectors.empty.title')}
    body={t('connectors.empty.body')}
  />
{:else if items.length > 0}
  <ul class="list">
    {#each items as connector (connector.id)}
      <li class="card">
        <div class="top">
          <div class="who">
            <h2>{connector.name}</h2>
            <p class="muted">
              <span class="tag">{t(`connectors.kind.${connector.kind}`)}</span>
              {describeSource(connector.kind, connector.config)}
            </p>
            <p class="muted small-text">
              {t('connectors.col.fetched')}:
              {connector.last_fetched_at
                ? formatWhen(connector.last_fetched_at, tag)
                : t('connectors.never')}
              {#if connector.dataset_id !== null}
                ·
                <a href={resolve('/datasets/[id]', { id: String(connector.dataset_id) })}>
                  {t('connectors.openDataset')}
                </a>
              {/if}
            </p>
            {#if connector.secret_fields.length > 0}
              <p class="muted small-text">
                <Icon name="check" size={14} />
                {t('connectors.secret', { names: connector.secret_fields.join(', ') })}
              </p>
            {/if}
          </div>
          <div class="actions">
            {#if canEdit()}
              <button
                type="button"
                class="btn"
                disabled={busy.has(connector.id)}
                onclick={() => test(connector)}
              >
                {busy.has(connector.id) && !started.has(connector.id)
                  ? t('connectors.testing')
                  : t('connectors.test')}
              </button>
              <button
                type="button"
                class="btn btn-primary"
                disabled={busy.has(connector.id)}
                onclick={() => fetchData(connector)}
              >
                {connector.last_fetched_at ? t('connectors.refresh') : t('connectors.fetch')}
              </button>
              {#if confirming === connector.id}
                <button type="button" class="btn danger" onclick={() => remove(connector)}>
                  {t('connectors.delete.yes')}
                </button>
                <button type="button" class="btn" onclick={() => (confirming = null)}>
                  {t('jobs.cancel')}
                </button>
              {:else}
                <button type="button" class="btn" onclick={() => (confirming = connector.id)}>
                  <Icon name="trash" size={16} />
                  {t('connectors.delete')}
                </button>
              {/if}
            {/if}
          </div>
        </div>

        {#if confirming === connector.id}
          <p class="warn" role="alert">
            <Icon name="alert" size={16} />
            {t('connectors.delete.confirm', { name: connector.name })}
          </p>
        {/if}
        {#if problems.get(connector.id)}
          <p class="problem" role="alert">
            <Icon name="alert" size={18} />
            {problems.get(connector.id)}
          </p>
        {/if}
        {#if started.get(connector.id)}
          {@const run = started.get(connector.id)}
          {#if run}
            <p class="ok" role="status">
              <Icon name="check" size={16} />
              {t('connectors.started', { version: run.version })}
              <a href={resolve('/datasets/[id]', { id: String(run.dataset_id) })}>
                {t('connectors.openDataset')}
              </a>
            </p>
          {/if}
        {/if}
        {#if previews.get(connector.id)}
          {@const preview = previews.get(connector.id)}
          {#if preview}
            <p class="ok" role="status">
              <Icon name="check" size={16} />
              {t('connectors.test.ok')}
            </p>
            <div class="scroll">
              <table class="table">
                <thead>
                  <tr>
                    {#each preview.columns as column, i (i)}<th>{column}</th>{/each}
                  </tr>
                </thead>
                <tbody>
                  {#each preview.rows as row, r (r)}
                    <tr>
                      {#each row as value, c (c)}<td>{cell(value)}</td>{/each}
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          {/if}
        {/if}
      </li>
    {/each}
  </ul>
{/if}

<style>
  .head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--s-4);
    margin-bottom: var(--s-4);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .small-text {
    font-size: var(--fs-xs);
  }

  .list {
    display: flex;
    flex-direction: column;
    gap: var(--s-3);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .card {
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--s-4);
  }

  .who {
    min-width: 0;
  }

  .who p {
    margin-top: var(--s-1);
    overflow-wrap: anywhere;
  }

  .tag {
    margin-right: var(--s-2);
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-1);
    font-size: var(--fs-xs);
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
  }

  .danger {
    border-color: var(--c-err);
    color: var(--c-err);
  }

  .problem,
  .warn,
  .ok {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--s-2);
    margin-top: var(--s-3);
  }

  .problem {
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .warn {
    color: var(--c-warn);
  }

  .ok {
    color: var(--c-ok);
  }

  .scroll {
    margin-top: var(--s-2);
    overflow-x: auto;
  }
</style>
