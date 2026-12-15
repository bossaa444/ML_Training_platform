<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { resolve } from '$app/paths';
  import { ApiError } from '#lib/api/client.js';
  import {
    ENCODINGS,
    datasetKind,
    isZipName,
    listDatasets,
    uploadCsv,
    type Dataset,
    type UploadOptions
  } from '#lib/api/datasets.js';
  import { cancelJob } from '#lib/api/jobs.js';
  import DatasetStatus from '#lib/components/DatasetStatus.svelte';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import ImageImportDialog from '#lib/components/ImageImportDialog.svelte';
  import ImportMenu, { type ImportChoice } from '#lib/components/ImportMenu.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import { describeError, messageFor, stageLabel } from '#lib/errors.js';
  import { formatBytes, formatCount, formatWhen } from '#lib/format.js';
  import { describeWarning } from '#lib/images.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { refreshSummary } from '#lib/jobs.svelte.js';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { projects } from '#lib/projects.svelte.js';
  import { percent } from '#lib/jobs-format.js';
  import { UploadQueue } from '#lib/uploads.svelte.js';

  const PAGE = 50;
  const POLL_MS = 2000;

  let items = $state<Dataset[]>([]);
  let total = $state(0);
  let limit = $state(PAGE);
  let loading = $state(true);
  let loadFailed = $state(false);
  let actionError = $state<string | null>(null);
  let encoding = $state('auto');
  let fileInput = $state<HTMLInputElement | null>(null);
  let dragging = $state(false);
  let dragDepth = 0;
  let importing = $state<'zip' | 'folder' | null>(null);
  let zipFile = $state<File | null>(null);
  let started = $state(false);

  /** The server refuses an upload that names no project. */
  const uploadInProject = (file: File, options: Omit<UploadOptions, 'projectId'>) => {
    if (projects.current === null) return Promise.reject(new ApiError(422, 'project.required'));
    return uploadCsv(file, { ...options, projectId: projects.current });
  };
  const queue = new UploadQueue({ upload: uploadInProject, onUploaded: () => void load() });

  const processing = $derived(items.filter((d) => d.latest?.status === 'processing'));

  async function load() {
    try {
      const page = await listDatasets(limit, 0, projects.current);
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

  async function cancelImport(jobId: number | undefined) {
    if (jobId === undefined) return;
    actionError = null;
    try {
      await cancelJob(jobId);
    } catch (error) {
      actionError = describeError(error);
    }
    await load();
  }

  // ---- choosing and dropping files --------------------------------------------------------

  function chooseImport(choice: ImportChoice) {
    started = false;
    if (choice === 'table') {
      importing = null;
      fileInput?.click();
    } else {
      importing = choice;
    }
  }

  function imported() {
    importing = null;
    zipFile = null;
    started = true;
    void load();
  }

  function choose(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    queue.add(Array.from(input.files ?? []), encoding);
    input.value = ''; // so choosing the same file again still fires
  }

  const hasFiles = (event: DragEvent) =>
    canEdit() && (event.dataTransfer?.types.includes('Files') ?? false);

  function onDragEnter(event: DragEvent) {
    if (!hasFiles(event)) return;
    dragDepth++;
    dragging = true;
  }

  function onDragOver(event: DragEvent) {
    if (hasFiles(event)) event.preventDefault(); // required, or the browser refuses the drop
  }

  function onDragLeave(event: DragEvent) {
    if (!hasFiles(event)) return;
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) dragging = false;
  }

  function onDrop(event: DragEvent) {
    if (!hasFiles(event)) return;
    event.preventDefault();
    dragDepth = 0;
    dragging = false;
    const files = Array.from(event.dataTransfer?.files ?? []);
    // a zip is a set of pictures, not a table: open the picture import with it
    if (files.length === 1 && isZipName(files[0].name)) {
      started = false;
      zipFile = files[0];
      importing = 'zip';
      return;
    }
    queue.add(files, encoding);
  }

  // load again whenever another project is picked
  $effect(() => {
    void projects.current;
    untrack(() => void load());
  });

  onMount(() => {
    const poll = setInterval(() => {
      if (processing.length > 0 && !document.hidden) void load();
    }, POLL_MS);
    return () => clearInterval(poll);
  });

  const when = (iso: string) => formatWhen(iso, localeTag());
</script>

<svelte:window
  ondragenter={onDragEnter}
  ondragover={onDragOver}
  ondragleave={onDragLeave}
  ondrop={onDrop}
/>

<div class="head">
  <div>
    <h1>{t('nav.datasets')}</h1>
    {#if !loading && !loadFailed}
      <p class="muted">{t('datasets.total', { count: total })}</p>
    {/if}
  </div>
  {#if canEdit()}
    <div class="actions">
      <input
        bind:this={fileInput}
        type="file"
        accept=".csv,text/csv"
        multiple
        hidden
        onchange={choose}
      />
      <ImportMenu onchoose={chooseImport} />
    </div>
  {/if}
</div>

{#if canEdit() && importing}
  <ImageImportDialog
    mode={importing}
    bind:file={zipFile}
    onclose={() => ((importing = null), (zipFile = null))}
    ondone={imported}
  />
{/if}

{#if started}
  <p class="notice" role="status">
    <Icon name="check" size={16} />
    {t('images.import.started')}
  </p>
{/if}

{#if canEdit()}
  <details class="options">
    <summary>{t('datasets.options')}</summary>
    <label>
      <span>{t('datasets.encoding')}</span>
      <select bind:value={encoding}>
        {#each ENCODINGS as code (code)}
          <option value={code}>{t(`datasets.encoding.${code}`)}</option>
        {/each}
      </select>
    </label>
    <p class="muted measure">{t('datasets.encoding.help')}</p>
  </details>
{/if}

{#if actionError}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {actionError}
  </p>
{/if}

<div class="grid">
  <section aria-label={t('nav.datasets')} class="main">
    {#if queue.items.length > 0}
      <ul class="uploads" aria-label={t('datasets.upload')}>
        {#each queue.items as item (item.key)}
          <li data-state={item.state}>
            <div class="upload-head">
              <span class="file-name">{item.name}</span>
              <span class="muted size">{formatBytes(item.size, localeTag())}</span>
              {#if item.state === 'failed'}
                <button type="button" class="btn small" onclick={() => queue.dismiss(item.key)}>
                  {t('datasets.upload.dismiss')}
                </button>
              {:else}
                <button type="button" class="btn small" onclick={() => queue.cancel(item.key)}>
                  {t('datasets.upload.cancel')}
                </button>
              {/if}
            </div>
            {#if item.state === 'uploading'}
              <ProgressBar
                value={item.size ? Math.min(99, Math.round((item.loaded / item.size) * 100)) : 0}
                label={`${t('datasets.upload.sending')} ${item.name}`}
              />
            {:else if item.state === 'queued'}
              <p class="muted">{t('datasets.upload.waiting')}</p>
            {:else if item.error}
              <p class="problem inline" role="alert">
                <Icon name="alert" size={16} />
                <span>{t('datasets.upload.failed')}: {messageFor(item.error)}</span>
              </p>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}

    {#if loading}
      <p class="muted" role="status">{t('datasets.loading')}</p>
    {:else if loadFailed && items.length === 0}
      <p class="problem" role="alert">
        <Icon name="alert" size={18} />
        {t('datasets.loadError')}
        <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
      </p>
    {:else if items.length === 0}
      <EmptyState
        icon="datasets"
        title={t('datasets.empty.title')}
        body={t('datasets.empty.body')}
      />
    {:else}
      <table class="table fixed">
        <colgroup>
          <col />
          <col class="c-status" />
          <col class="c-num" />
          <col class="c-cols" />
          <col class="c-num" />
        </colgroup>
        <thead>
          <tr>
            <th>{t('col.name')}</th>
            <th>{t('datasets.col.status')}</th>
            <th class="num">{t('col.rows')}</th>
            <th class="num">{t('datasets.col.columns')}</th>
            <th class="num">{t('col.size')}</th>
          </tr>
        </thead>
        <tbody>
          {#each items as dataset (dataset.id)}
            {@const version = dataset.latest}
            <tr>
              <td>
                <a
                  class="open"
                  href={resolve('/datasets/[id]', { id: String(dataset.id) })}
                  aria-label={t('datasets.open', { name: dataset.name })}
                >
                  <IdBand kind="DS" n={dataset.id} name={dataset.name} />
                </a>
                {#if datasetKind(dataset) === 'image'}
                  <span class="kind" data-kind="image">{t('images.kind.image')}</span>
                {/if}
                {#if version}
                  <p class="sub" title={version.original_filename}>
                    {version.version > 1 ? `v${version.version} · ` : ''}{version.original_filename}
                    · {t('datasets.uploadedAt', {
                      when: when(version.created_at)
                    })}
                  </p>
                  {#if version.status === 'failed' && version.error_code}
                    <p class="problem inline" role="alert" title={version.error_detail ?? ''}>
                      <Icon name="alert" size={16} />
                      <span>{messageFor({ code: version.error_code, params: {} })}</span>
                    </p>
                  {/if}
                  {#each version.warnings as warning (warning)}
                    {@const info = describeWarning(warning)}
                    <p class="warning">
                      <Icon name="alert" size={16} />
                      <span>{t(info.key, { count: info.count ?? 0 })}</span>
                    </p>
                  {/each}
                {/if}
              </td>
              <td>
                {#if version}
                  <DatasetStatus status={version.status} />
                  {#if version.status === 'processing' && version.job}
                    <ProgressBar
                      value={percent({ progress: version.job.progress, status: 'running' })}
                      label={`${t('datasets.status.processing')} DS-${dataset.id}`}
                    />
                  {/if}
                {/if}
              </td>
              <td class="num">{formatCount(version?.rows, localeTag())}</td>
              <td class="num">{formatCount(version?.columns?.length, localeTag())}</td>
              <td class="num">
                {version?.size_bytes != null ? formatBytes(version.size_bytes, localeTag()) : '–'}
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
    {/if}
  </section>

  <aside class="running" aria-label={t('jobs.runningNow')}>
    <h2>{t('jobs.runningNow')}</h2>
    {#if processing.length === 0}
      <p class="muted">{t('datasets.running.none')}</p>
    {:else}
      <ul>
        {#each processing as dataset (dataset.id)}
          {@const job = dataset.latest?.job}
          <li>
            <IdBand kind="DS" n={dataset.id} name={dataset.name} />
            {#if job}
              <ProgressBar
                value={percent({ progress: job.progress, status: 'running' })}
                label={`${t('datasets.status.processing')} DS-${dataset.id}`}
              />
              <div class="run-foot">
                <span class="muted">
                  {job.status === 'queued'
                    ? t('jobs.status.queued')
                    : job.stage
                      ? stageLabel(job.stage)
                      : t('jobs.status.running')}
                </span>
                {#if canEdit()}
                  <button type="button" class="btn small" onclick={() => cancelImport(job.id)}>
                    {t('jobs.cancel')}
                  </button>
                {/if}
              </div>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
    <a class="all" href={resolve('/jobs')}>{t('datasets.running.all')}</a>
  </aside>
</div>

{#if dragging}
  <div class="drop" aria-hidden="true">
    <Icon name="upload" size={32} />
    <p>{t('datasets.drop')}</p>
  </div>
{/if}

<style>
  .head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--s-4);
    margin-bottom: var(--s-3);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .options {
    margin-bottom: var(--s-5);
  }

  .options summary {
    width: max-content;
    color: var(--c-text-muted);
    cursor: pointer;
  }

  .options label {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    width: max-content;
    margin-top: var(--s-3);
  }

  select {
    min-height: 2rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .options p {
    margin-top: var(--s-2);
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

  .problem :global(svg),
  .warning :global(svg) {
    flex-shrink: 0;
  }

  .problem.inline {
    flex-wrap: nowrap;
    align-items: flex-start;
    margin: var(--s-1) 0 0;
    padding: 0;
    border: 0;
    background: transparent;
    font-size: var(--fs-xs);
  }

  .notice {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    margin-bottom: var(--s-4);
    color: var(--c-ok);
  }

  .kind {
    display: inline-block;
    margin-inline-start: var(--s-2);
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    vertical-align: middle;
  }

  .warning {
    display: flex;
    align-items: flex-start;
    gap: var(--s-1);
    margin-top: var(--s-1);
    color: var(--c-warn);
    font-size: var(--fs-xs);
  }

  .grid {
    display: grid;
    grid-template-columns: minmax(0, 13fr) minmax(16rem, 7fr);
    gap: var(--s-5);
    align-items: start;
  }

  .main {
    min-width: 0;
  }

  .uploads {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    margin: 0 0 var(--s-4);
    padding: 0;
    list-style: none;
  }

  .uploads li {
    padding: var(--s-3);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .upload-head {
    display: flex;
    align-items: center;
    gap: var(--s-3);
    margin-bottom: var(--s-2);
  }

  .file-name {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-weight: 600;
  }

  .size {
    white-space: nowrap;
  }

  .small {
    min-height: 1.75rem;
    padding: 0 var(--s-3);
  }

  .c-status {
    width: 10.5rem;
  }

  .c-num {
    width: 6.75rem;
  }

  .c-cols {
    width: 5.75rem;
  }

  .open {
    display: inline-flex;
    max-width: 100%;
    color: inherit;
    text-decoration: none;
  }

  .open:hover :global(.name) {
    text-decoration: underline;
  }

  .sub {
    margin-top: var(--s-1);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .more {
    margin-top: var(--s-3);
  }

  .running {
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .running h2 {
    margin-bottom: var(--s-3);
  }

  .running ul {
    display: flex;
    flex-direction: column;
    gap: var(--s-4);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .run-foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-2);
    margin-top: var(--s-1);
  }

  .all {
    display: inline-block;
    margin-top: var(--s-4);
  }

  .drop {
    position: fixed;
    inset: var(--s-4);
    z-index: 20;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: var(--s-2);
    border: 2px dashed var(--c-select);
    border-radius: var(--r-2);
    background: color-mix(in srgb, var(--c-select-tint) 92%, transparent);
    color: var(--c-select);
    font-size: var(--fs-lg);
    font-weight: 600;
    pointer-events: none;
  }

  @media (max-width: 1100px) {
    .grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
