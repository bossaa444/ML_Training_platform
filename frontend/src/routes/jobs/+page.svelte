<script lang="ts">
  import { onMount, tick, untrack } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { projects } from '#lib/projects.svelte.js';
  import { ApiError, cancelJob, createJob, followJob, listJobs, type Job } from '#lib/api/jobs.js';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import StatusBadge from '#lib/components/StatusBadge.svelte';
  import { stageLabel } from '#lib/errors.js';
  import { t } from '#lib/i18n/index.svelte.js';
  import { refreshSummary } from '#lib/jobs.svelte.js';
  import { durationParts, durationSeconds, errorKey, isActive, percent } from '#lib/jobs-format.js';

  const PAGE = 50;
  const POLL_MS = 2000;

  let items = $state<Job[]>([]);
  let total = $state(0);
  let limit = $state(PAGE);
  let loading = $state(true);
  let loadFailed = $state(false);
  let actionError = $state<string | null>(null);
  let selectedId = $state<number | null>(null);
  let now = $state(Date.now());
  let creating = $state(false);
  const cancelling = new SvelteSet<number>();

  const selected = $derived(items.find((j) => j.id === selectedId) ?? null);
  const anyActive = $derived(items.some(isActive));

  async function load() {
    try {
      const page = await listJobs({ limit, projectId: projects.current });
      items = page.items;
      total = page.total;
      loadFailed = false;
    } catch {
      loadFailed = true;
    } finally {
      loading = false;
    }
    void refreshSummary();
  }

  function describe(error: unknown): string {
    return t(errorKey(error instanceof ApiError ? error.code : 'api.error'));
  }

  let detailEl = $state<HTMLElement | null>(null);

  async function select(id: number) {
    selectedId = id;
    // On a narrow screen the details sit below a long table; bring them into view.
    // 'nearest' leaves the page alone when they are already visible (wide layout).
    await tick();
    detailEl?.scrollIntoView?.({ block: 'nearest' });
  }

  async function runTest() {
    creating = true;
    actionError = null;
    try {
      const job = await createJob('sleep', { seconds: 20, steps: 20 });
      selectedId = job.id;
      await load();
    } catch (error) {
      actionError = describe(error);
    } finally {
      creating = false;
    }
  }

  async function cancel(job: Job) {
    actionError = null;
    cancelling.add(job.id);
    try {
      await cancelJob(job.id);
      await load();
    } catch (error) {
      actionError = describe(error);
      await load();
    } finally {
      cancelling.delete(job.id);
    }
  }

  // Follow the selected job live; the list below it refreshes on a slower poll.
  $effect(() => {
    const id = selectedId;
    if (id === null) return;
    const job = items.find((j) => j.id === id);
    if (!job || !isActive(job)) return;
    return followJob(
      id,
      (update) => {
        items = items.map((j) => (j.id === update.id ? update : j));
      },
      () => void load()
    );
  });

  // load again whenever another project is picked
  $effect(() => {
    void projects.current;
    untrack(() => void load());
  });

  onMount(() => {
    const poll = setInterval(() => {
      now = Date.now();
      if (anyActive && !document.hidden) void load();
    }, POLL_MS);
    return () => clearInterval(poll);
  });

  function elapsed(job: Job): string {
    const seconds = durationSeconds(job, now);
    if (seconds === null) return '–';
    const parts = durationParts(seconds);
    return t(parts.key, parts.params);
  }

  const startedAt = (job: Job) =>
    job.started_at ? new Date(job.started_at).toLocaleTimeString() : '–';
</script>

<div class="head">
  <div>
    <h1>{t('nav.jobs')}</h1>
    {#if !loading && !loadFailed}
      <p class="muted">{t('jobs.total', { count: total })}</p>
    {/if}
  </div>
  <div class="actions">
    <button type="button" class="btn" onclick={() => load()}>
      <Icon name="refresh" size={18} />
      {t('jobs.refresh')}
    </button>
    {#if canEdit()}
      <button
        type="button"
        class="btn btn-primary"
        onclick={runTest}
        disabled={creating}
        aria-busy={creating}
        title={t('jobs.runTest.help')}
      >
        {t('jobs.runTest')}
      </button>
    {/if}
  </div>
</div>

{#if actionError}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {actionError}
  </p>
{/if}

{#if loading}
  <p class="muted" role="status">{t('jobs.loading')}</p>
{:else if loadFailed && items.length === 0}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {t('jobs.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else if items.length === 0}
  <EmptyState icon="jobs" title={t('jobs.empty.title')} body={t('jobs.empty.body')} />
{:else}
  <div class="layout">
    <section aria-label={t('nav.jobs')} class="list">
      <table class="table fixed">
        <colgroup>
          <col />
          <col class="c-status" />
          <col class="c-progress" />
          <col class="c-time" />
          <col class="c-action" />
        </colgroup>
        <thead>
          <tr>
            <th>{t('jobs.col.job')}</th>
            <th>{t('jobs.col.status')}</th>
            <th>{t('jobs.col.progress')}</th>
            <th class="num">{t('jobs.col.duration')}</th>
            <th><span class="sr-only">{t('jobs.cancel')}</span></th>
          </tr>
        </thead>
        <tbody>
          {#each items as job (job.id)}
            <tr aria-selected={selectedId === job.id}>
              <td>
                <button type="button" class="row-btn" onclick={() => select(job.id)}>
                  <IdBand kind="JOB" n={job.id} name={t(`jobs.type.${job.type}`)} />
                </button>
              </td>
              <td>
                <StatusBadge
                  status={job.status}
                  cancelling={job.cancel_requested && job.status === 'running'}
                />
              </td>
              <td>
                {#if !job.started_at}
                  <!-- Never started (waiting, or cancelled while waiting): there is no progress to show. -->
                  <span class="muted">–</span>
                {:else}
                  <ProgressBar
                    value={percent(job)}
                    label={`${t('jobs.col.progress')} JOB-${job.id}`}
                  />
                {/if}
              </td>
              <td class="num">{elapsed(job)}</td>
              <td class="num">
                {#if isActive(job) && canEdit()}
                  <button
                    type="button"
                    class="btn small"
                    onclick={() => cancel(job)}
                    disabled={cancelling.has(job.id) || job.cancel_requested}
                  >
                    {t('jobs.cancel')}
                  </button>
                {/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>

      {#if items.length < total}
        <button type="button" class="btn more" onclick={() => ((limit += PAGE), load())}>
          {t('jobs.more')}
        </button>
      {/if}
    </section>

    <aside class="detail" aria-label={t('jobs.detail.title')} bind:this={detailEl}>
      <h2>{t('jobs.detail.title')}</h2>
      {#if selected}
        <div class="who">
          <IdBand kind="JOB" n={selected.id} name={t(`jobs.type.${selected.type}`)} />
        </div>
        <dl>
          <dt>{t('jobs.col.status')}</dt>
          <dd>
            <StatusBadge
              status={selected.status}
              cancelling={selected.cancel_requested && selected.status === 'running'}
            />
            {#if isActive(selected)}<span class="live">{t('jobs.detail.live')}</span>{/if}
          </dd>
          {#if selected.stage}
            <dt>{t('jobs.detail.stage')}</dt>
            <dd>{stageLabel(selected.stage)}</dd>
          {/if}
          <dt>{t('jobs.col.started')}</dt>
          <dd>{startedAt(selected)}</dd>
          <dt>{t('jobs.detail.createdBy')}</dt>
          <dd>{selected.created_by ?? t('jobs.detail.unknown')}</dd>
        </dl>

        {#if selected.error_code}
          <p class="problem" role="alert">
            <Icon name="alert" size={18} />
            {t(errorKey(selected.error_code))}
          </p>
          {#if selected.error_detail}<p class="muted detail-text">{selected.error_detail}</p>{/if}
        {/if}

        <h3>{t('jobs.detail.log')}</h3>
        {#if selected.log}
          <!-- A scrollable log must be focusable so keyboard users can scroll it (WCAG 2.1.1). -->
          <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
          <pre
            class="log"
            role="region"
            aria-label={t('jobs.detail.log')}
            tabindex="0">{selected.log}</pre>
        {:else}
          <p class="muted">{t('jobs.detail.noLog')}</p>
        {/if}
      {:else}
        <p class="muted">{t('jobs.detail.select')}</p>
      {/if}
    </aside>
  </div>
{/if}

<style>
  .head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--s-4);
    margin-bottom: var(--s-5);
  }

  .actions {
    display: flex;
    gap: var(--s-2);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .problem {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--s-2);
    margin-bottom: var(--s-4);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .layout {
    display: grid;
    grid-template-columns: minmax(0, 13fr) minmax(18rem, 7fr);
    gap: var(--s-5);
    align-items: start;
  }

  .c-status {
    width: 9.5rem;
  }

  .c-progress {
    width: 12rem;
  }

  .c-time {
    width: 7.5rem;
  }

  .c-action {
    width: 6rem;
  }

  .row-btn {
    display: block;
    width: 100%;
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .small {
    min-height: 1.75rem;
    padding: 0 var(--s-3);
  }

  .more {
    margin-top: var(--s-3);
  }

  .detail {
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .detail h2 {
    margin-bottom: var(--s-3);
  }

  .detail h3 {
    margin: var(--s-4) 0 var(--s-2);
    font-size: var(--fs-sm);
  }

  .who {
    margin-bottom: var(--s-3);
  }

  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: var(--s-1) var(--s-4);
    margin: 0;
  }

  dt {
    color: var(--c-text-muted);
  }

  dd {
    display: flex;
    align-items: center;
    gap: var(--s-3);
    margin: 0;
  }

  .live {
    color: var(--c-text-faint);
    font-size: var(--fs-xs);
  }

  .detail-text {
    margin: calc(-1 * var(--s-2)) 0 var(--s-2);
    overflow-wrap: anywhere;
  }

  .log {
    max-height: 18rem;
    margin: 0;
    padding: var(--s-3);
    overflow: auto;
    border: 1px solid var(--c-line);
    border-radius: var(--r-1);
    background: var(--c-ground);
    color: var(--c-text);
    font-size: var(--fs-xs);
    line-height: 1.5;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  @media (max-width: 1100px) {
    .layout {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
