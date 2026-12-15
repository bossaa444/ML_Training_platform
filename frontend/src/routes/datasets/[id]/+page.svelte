<script lang="ts">
  import { untrack } from 'svelte';
  import { canEdit } from '#lib/permissions.svelte.js';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import {
    datasetKind,
    deleteDataset,
    getDataset,
    getImageProfile,
    getProfile,
    getRows,
    startProfile,
    type DatasetDetail,
    type ImageProfile,
    type ProfileState,
    type RowFilter
  } from '#lib/api/datasets.js';
  import ColumnPanel from '#lib/components/ColumnPanel.svelte';
  import ConfirmDelete from '#lib/components/ConfirmDelete.svelte';
  import CorrelationGrid from '#lib/components/CorrelationGrid.svelte';
  import DataGrid from '#lib/components/DataGrid.svelte';
  import FilterBar, {
    ready as readyFilters,
    type DraftFilter
  } from '#lib/components/FilterBar.svelte';
  import Histogram from '#lib/components/Histogram.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import ImageGallery from '#lib/components/ImageGallery.svelte';
  import ImageProfileView from '#lib/components/ImageProfile.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import { describeError, messageFor } from '#lib/errors.js';
  import { formatStat, percentText } from '#lib/explore/columns.js';
  import { RowStore } from '#lib/explore/rows.svelte.js';
  import { pickVersion, requestedVersion, withQuery } from '#lib/explore/versions.js';
  import { formatBytes, formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  type Tab = 'data' | 'columns' | 'overview' | 'gallery';
  const TABLE_TABS: Tab[] = ['data', 'columns'];
  const IMAGE_TABS: Tab[] = ['overview', 'gallery', 'data'];
  const POLL_MS = 2000;

  const datasetId = $derived(Number(page.params.id));

  let detail = $state<DatasetDetail | null>(null);
  let loading = $state(true);
  let loadFailed = $state(false);
  // `?tab=columns` opens the summary directly, so a colleague can be sent straight to it.
  let chosenTab = $state<string | null>(page.url.searchParams.get('tab'));
  const isImage = $derived(detail ? datasetKind(detail) === 'image' : false);
  const TABS = $derived(isImage ? IMAGE_TABS : TABLE_TABS);
  // A tab the dataset kind does not have (or none chosen) falls back to its first tab.
  const tab = $derived<Tab>(TABS.find((name) => name === chosenTab) ?? TABS[0]);

  const version = $derived(
    pickVersion(detail?.versions ?? [], requestedVersion(page.url.searchParams))
  );
  const isReady = $derived(version?.status === 'ready');
  const columns = $derived(version?.columns ?? []);
  const tag = $derived(localeTag());

  // ---- the dataset itself -----------------------------------------------------------------

  let deleteError = $state<string | null>(null);

  async function remove() {
    deleteError = null;
    try {
      await deleteDataset(datasetId);
      await goto(resolve('/datasets'));
    } catch (error) {
      deleteError = describeError(error);
    }
  }

  async function load() {
    try {
      detail = await getDataset(datasetId);
      loadFailed = false;
    } catch {
      loadFailed = true;
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    void datasetId;
    loading = true;
    detail = null;
    void load();
  });

  $effect(() => {
    if (version?.status !== 'processing') return;
    const poll = setInterval(() => {
      if (!document.hidden) void load();
    }, POLL_MS);
    return () => clearInterval(poll);
  });

  // ---- data tab: rows, sort and filters ---------------------------------------------------

  let sort = $state<string | null>(null);
  let desc = $state(false);
  let drafts = $state<DraftFilter[]>([]);
  let applied = $state<RowFilter[]>([]);
  let appliedKey = '[]';
  let range = $state<[number, number]>([0, 0]);

  const store = $derived.by(() => {
    const current = version;
    if (!current || current.status !== 'ready') return null;
    // the pictures' own tabs do not read the manifest table
    if (isImage && tab !== 'data') return null;
    const id = datasetId;
    return new RowStore({ fetchRows: (query) => getRows(id, current.version, query) });
  });

  const query = $derived({ sort, desc, filters: applied });
  const queryKey = $derived(JSON.stringify([datasetId, query]));

  $effect(() => {
    const next = $state.snapshot(readyFilters(drafts));
    const key = JSON.stringify(next);
    const id = setTimeout(() => {
      if (key !== appliedKey) {
        appliedKey = key;
        applied = next;
      }
    }, 400);
    return () => clearTimeout(id);
  });

  $effect(() => {
    const current = store;
    const wanted = $state.snapshot(query);
    // reset() reads and writes the store's own state; that must not make this effect rerun
    if (current) untrack(() => current.reset(wanted));
  });

  function toggleSort(column: string) {
    if (sort !== column) {
      sort = column;
      desc = false;
    } else if (!desc) {
      desc = true;
    } else {
      sort = null;
      desc = false;
    }
  }

  // ---- column summary tab -----------------------------------------------------------------

  let profileState = $state<ProfileState | null>(null);
  let profileFailed = $state(false);
  let starting = $state(false);
  let selected = $state<string | null>(null);

  async function loadProfile() {
    if (!version || !isReady) return;
    try {
      profileState = await getProfile(datasetId, version.version);
      profileFailed = false;
    } catch {
      profileFailed = true;
    }
  }

  $effect(() => {
    if (tab !== 'columns' || !isReady) return;
    void loadProfile();
  });

  $effect(() => {
    if (tab !== 'columns' || profileState?.status !== 'processing') return;
    const poll = setInterval(() => void loadProfile(), 1500);
    return () => clearInterval(poll);
  });

  async function runProfile() {
    if (!version) return;
    starting = true;
    try {
      profileState = await startProfile(datasetId, version.version);
    } catch {
      profileFailed = true;
    } finally {
      starting = false;
    }
  }

  const profile = $derived(profileState?.status === 'ready' ? profileState.profile : null);
  const chosen = $derived(profile?.columns.find((c) => c.name === selected) ?? profile?.columns[0]);

  // ---- picture datasets: the summary of the pictures --------------------------------------

  let imageState = $state<ProfileState<ImageProfile> | null>(null);
  let imageFailed = $state(false);

  async function loadImageProfile() {
    if (!version || !isReady) return;
    const wanted = version.version;
    try {
      const next = await getImageProfile(datasetId, wanted);
      if (version?.version !== wanted) return;
      imageState = next;
      imageFailed = false;
    } catch {
      imageFailed = true;
    }
  }

  $effect(() => {
    if (!isImage || !isReady) return;
    void version?.version;
    void loadImageProfile();
  });

  $effect(() => {
    if (!isImage || imageState?.status !== 'processing') return;
    const poll = setInterval(() => void loadImageProfile(), 1500);
    return () => clearInterval(poll);
  });

  async function runImageProfile() {
    if (!version) return;
    starting = true;
    try {
      imageState = (await startProfile(
        datasetId,
        version.version
      )) as unknown as ProfileState<ImageProfile>;
    } catch {
      imageFailed = true;
    } finally {
      starting = false;
    }
  }

  const imageProfile = $derived(imageState?.status === 'ready' ? imageState.profile : null);
  const labeled = $derived(imageProfile ? imageProfile.labeled : null);

  // A different version has different columns, so a sort, filters or a chosen column from the
  // last one could point at something that no longer exists.
  $effect(() => {
    void version?.version;
    untrack(() => {
      sort = null;
      desc = false;
      drafts.length = 0;
      profileState = null;
      imageState = null;
      selected = null;
    });
  });

  function showVersion(number: number) {
    const address = withQuery(resolve('/datasets/[id]', { id: String(datasetId) }), {
      v: number,
      tab: tab === TABS[0] ? undefined : tab
    });
    // eslint-disable-next-line svelte/no-navigation-without-resolve -- the path comes from resolve(); only a query string is added
    void goto(address);
  }

  const versionLabel = (v: {
    version: number;
    rows: number | null;
    source_version: number | null;
  }) =>
    `v${v.version} · ${t('explore.version.rows', { rows: formatCount(v.rows, tag) })}${
      v.source_version ? ` · ${t('explore.version.from', { n: v.source_version })}` : ''
    }`;

  // ---- tabs -------------------------------------------------------------------------------

  function onTabKey(event: KeyboardEvent) {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    chosenTab = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length];
    document.getElementById(`tab-${chosenTab}`)?.focus();
  }
</script>

<p class="back">
  <a href={resolve('/datasets')}>
    <Icon name="chevron-left" size={16} />
    {t('explore.back')}
  </a>
</p>

{#if loading}
  <p class="muted" role="status">{t('explore.loading')}</p>
{:else if loadFailed || !detail || !version}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {t('explore.loadError')}
    <button type="button" class="btn" onclick={() => load()}>{t('api.retry')}</button>
  </p>
{:else}
  <header class="head">
    <h1><IdBand kind="DS" n={detail.id} name={detail.name} /></h1>
    <div class="head-row">
      {#if isImage}
        <p class="badges">
          <span class="badge">{t('images.kind.image')}</span>
          {#if labeled !== null}
            <span class="badge" class:off={!labeled}>
              {labeled ? t('images.labeled') : t('images.unlabeled')}
            </span>
          {/if}
        </p>
      {/if}
      {#if isReady && isImage}
        <p class="muted">
          {#if imageProfile}
            {imageProfile.labeled
              ? t('images.meta', {
                  images: formatCount(imageProfile.images, tag),
                  classes: formatCount(imageProfile.classes.length, tag)
                })
              : t('images.meta.unlabeled', { images: formatCount(imageProfile.images, tag) })}
          {:else}
            {t('images.meta.unlabeled', { images: formatCount(version.rows, tag) })}
          {/if}
        </p>
      {:else if isReady}
        <p class="muted">
          {t('explore.meta', {
            rows: formatCount(version.rows, tag),
            columns: formatCount(columns.length, tag),
            size: version.size_bytes != null ? formatBytes(version.size_bytes, tag) : '–'
          })}
        </p>
      {/if}
      {#if detail.versions.length > 1}
        <label class="version">
          <span>{t('explore.version.label')}</span>
          <select
            value={version.version}
            onchange={(event) => showVersion(Number(event.currentTarget.value))}
          >
            {#each detail.versions as v (v.version)}
              <option value={v.version}>{versionLabel(v)}</option>
            {/each}
          </select>
        </label>
      {/if}
      {#if isReady && canEdit()}
        <!-- The path comes from resolve(); only a query string is added to it. -->
        <!-- eslint-disable svelte/no-navigation-without-resolve -->
        <div class="head-actions">
          {#if !isImage}
            <a
              class="btn"
              href={withQuery(resolve('/datasets/[id]/prepare', { id: String(detail.id) }), {
                v: version.version
              })}
            >
              <Icon name="refresh" size={16} />
              {t('explore.prepare')}
            </a>
          {/if}
          {#if !isImage || labeled}
            <a
              class="btn btn-primary"
              href={withQuery(resolve('/datasets/[id]/train', { id: String(detail.id) }), {
                v: version.version
              })}
            >
              <Icon name="chevron-right" size={16} />
              {isImage ? t('images.train') : t('explore.train')}
            </a>
          {/if}
          <ConfirmDelete
            label={t('delete.dataset')}
            warning={t('delete.dataset.confirm', { name: detail.name })}
            onconfirm={remove}
          />
          {#if deleteError}
            <p class="problem" role="alert"><Icon name="alert" size={18} />{deleteError}</p>
          {/if}
        </div>
        <!-- eslint-enable svelte/no-navigation-without-resolve -->
      {/if}
    </div>
  </header>

  {#if version.status === 'processing'}
    <div class="notice" role="status">
      <p>{t('explore.notReady.processing')}</p>
      {#if version.job}
        <ProgressBar
          value={Math.round(version.job.progress * 100)}
          label={t('datasets.status.processing')}
        />
      {/if}
    </div>
  {:else if !isReady}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      <span>
        {t('explore.notReady.failed')}
        {#if version.error_code}{messageFor({ code: version.error_code, params: {} })}{/if}
      </span>
    </p>
  {:else}
    <div class="tabs" role="tablist" aria-label={t('explore.tabs')}>
      {#each TABS as name (name)}
        <button
          type="button"
          role="tab"
          onkeydown={onTabKey}
          id={`tab-${name}`}
          aria-selected={tab === name}
          aria-controls={`panel-${name}`}
          tabindex={tab === name ? 0 : -1}
          onclick={() => (chosenTab = name)}
        >
          {name === 'overview' || name === 'gallery'
            ? t(`images.tab.${name}`)
            : t(`explore.tab.${name}`)}
        </button>
      {/each}
    </div>

    {#if tab === 'overview' || tab === 'gallery'}
      <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} class="summary">
        {#if imageFailed && !imageState}
          <p class="problem" role="alert">
            <Icon name="alert" size={18} />
            {t('profile.failed')}
            <button type="button" class="btn" onclick={() => loadImageProfile()}>
              {t('api.retry')}
            </button>
          </p>
        {:else if !imageState}
          <p class="muted" role="status">{t('explore.loading')}</p>
        {:else if imageState.status === 'processing'}
          <div class="notice" role="status">
            <p>{t('images.profile.processing')}</p>
            <ProgressBar
              value={Math.round(imageState.progress * 100)}
              label={t('images.profile.processing')}
            />
          </div>
        {:else if imageProfile}
          {#if !imageProfile.labeled}
            <p class="notice">{t('images.unlabeled.help')}</p>
          {/if}
          {#if tab === 'overview'}
            <ImageProfileView profile={imageProfile} />
          {:else}
            <ImageGallery
              {datasetId}
              version={version.version}
              classes={imageProfile.classes}
              labeled={imageProfile.labeled}
            />
          {/if}
        {:else}
          <div class="notice">
            <p>
              {imageState.status === 'failed'
                ? imageState.error_code
                  ? messageFor({ code: imageState.error_code, params: {} })
                  : t('profile.failed')
                : t('profile.none')}
            </p>
            {#if canEdit()}
              <button type="button" class="btn" disabled={starting} onclick={runImageProfile}>
                <Icon name="refresh" size={16} />
                {t('profile.run')}
              </button>
            {/if}
          </div>
        {/if}
      </div>
    {:else if tab === 'data'}
      <div id="panel-data" role="tabpanel" aria-labelledby="tab-data" class="data">
        <FilterBar columns={columns.map((c) => c.name)} bind:filters={drafts} />

        {#if store?.error}
          <p class="problem" role="alert">
            <Icon name="alert" size={18} />
            {messageFor(store.error)}
            <button type="button" class="btn" onclick={() => store?.retry()}>
              {t('api.retry')}
            </button>
          </p>
        {/if}

        {#if store}
          <p class="status muted" role="status">
            {#if store.total === null}
              {t('explore.grid.loading')}
            {:else if store.total === 0}
              {t('explore.grid.empty')}
            {:else}
              {t('explore.grid.range', {
                from: formatCount(range[0], tag),
                to: formatCount(range[1], tag),
                total: formatCount(store.total, tag)
              })}
            {/if}
          </p>
          <DataGrid
            {columns}
            {store}
            {sort}
            {desc}
            resetKey={queryKey}
            onsort={toggleSort}
            onrange={(first, last) => (range = [first, last])}
          />
        {/if}
      </div>
    {:else}
      <div id="panel-columns" role="tabpanel" aria-labelledby="tab-columns" class="summary">
        {#if profileFailed && !profileState}
          <p class="problem" role="alert">
            <Icon name="alert" size={18} />
            {t('profile.failed')}
            <button type="button" class="btn" onclick={() => loadProfile()}>
              {t('api.retry')}
            </button>
          </p>
        {:else if !profileState}
          <p class="muted" role="status">{t('explore.loading')}</p>
        {:else if profileState.status === 'processing'}
          <div class="notice" role="status">
            <p>{t('profile.processing')}</p>
            <ProgressBar
              value={Math.round(profileState.progress * 100)}
              label={t('profile.processing')}
            />
          </div>
        {:else if profile}
          <div class="split">
            <table class="table fixed" aria-label={t('explore.tab.columns')}>
              <colgroup>
                <col />
                <col class="c-missing" />
                <col class="c-distinct" />
                <col class="c-range" />
                <col class="c-shape" />
              </colgroup>
              <thead>
                <tr>
                  <th>{t('profile.col.name')}</th>
                  <th class="num">{t('profile.col.missing')}</th>
                  <th class="num">{t('profile.col.distinct')}</th>
                  <th class="num">{t('profile.col.range')}</th>
                  <th>{t('profile.col.shape')}</th>
                </tr>
              </thead>
              <tbody>
                {#each profile.columns as column (column.name)}
                  <tr aria-selected={chosen?.name === column.name}>
                    <td>
                      <button type="button" class="pick" onclick={() => (selected = column.name)}>
                        <span class="pick-name" title={column.name}>{column.name}</span>
                        <span class="pick-type">
                          {t(`profile.kind.${column.kind}`)} · {column.type}
                        </span>
                      </button>
                    </td>
                    <td class="num">{percentText(column.null_ratio, tag)}</td>
                    <td class="num">{formatCount(column.distinct, tag)}</td>
                    <td class="num range">
                      {#if column.kind === 'numeric' || column.kind === 'temporal'}
                        {formatStat(column.min, tag)} – {formatStat(column.max, tag)}
                      {:else}
                        –
                      {/if}
                    </td>
                    <td>
                      {#if column.histogram}
                        <Histogram
                          histogram={column.histogram}
                          height={28}
                          label={t('profile.hist.alt', {
                            column: column.name,
                            bins: column.histogram.counts.length,
                            min: formatStat(column.min, tag),
                            max: formatStat(column.max, tag)
                          })}
                        />
                      {:else if column.top && column.top[0]}
                        <span class="top1" title={column.top[0].value}>{column.top[0].value}</span>
                      {/if}
                    </td>
                  </tr>
                {/each}
              </tbody>
            </table>

            <aside class="detail" aria-label={t('profile.hist.title')}>
              {#if chosen}
                <ColumnPanel column={chosen} exact={profile?.exact ?? true} />
              {:else}
                <p class="muted">{t('profile.select')}</p>
              {/if}
            </aside>
          </div>

          <section class="correlation">
            <h2>{t('profile.corr.title')}</h2>
            {#if profile.correlation}
              <p class="muted measure">{t('profile.corr.help')}</p>
              <CorrelationGrid correlation={profile.correlation} />
              {#if profile.correlation.truncated}
                <p class="muted">
                  {t('profile.corr.truncated', { count: profile.correlation.columns.length })}
                </p>
              {/if}
            {:else}
              <p class="muted">{t('profile.corr.none')}</p>
            {/if}
          </section>
        {:else}
          <div class="notice">
            <p>
              {profileState.status === 'failed'
                ? profileState.error_code
                  ? messageFor({ code: profileState.error_code, params: {} })
                  : t('profile.failed')
                : t('profile.none')}
            </p>
            {#if canEdit()}
              <button type="button" class="btn" disabled={starting} onclick={runProfile}>
                <Icon name="refresh" size={16} />
                {t('profile.run')}
              </button>
            {/if}
            {#if profileFailed}
              <span class="fail" role="alert">{t('error.api.error')}</span>
            {/if}
          </div>
        {/if}
      </div>
    {/if}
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

  .head {
    margin-bottom: var(--s-4);
  }

  .head h1 {
    display: flex;
    min-width: 0;
  }

  .muted {
    color: var(--c-text-muted);
  }

  .head-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-4);
  }

  .head-actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
    margin-left: auto;
  }

  .head-actions .btn {
    text-decoration: none;
  }

  .badges {
    display: flex;
    gap: var(--s-2);
  }

  .badge {
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-1);
    font-size: var(--fs-xs);
  }

  .badge.off {
    border-color: var(--c-warn);
    background: var(--c-warn-tint);
    color: var(--c-warn);
  }

  .version {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    color: var(--c-text-muted);
  }

  .version select {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .problem,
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

  .problem {
    border-color: var(--c-err);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .fail {
    color: var(--c-err);
  }

  .notice :global(.wrap) {
    flex: 1;
    min-width: 12rem;
  }

  .tabs {
    display: flex;
    gap: var(--s-1);
    margin-bottom: var(--s-4);
    border-bottom: 1px solid var(--c-line-strong);
  }

  .tabs button {
    margin-bottom: -1px;
    padding: var(--s-2) var(--s-4);
    border: 1px solid transparent;
    border-bottom: 0;
    border-radius: var(--r-2) var(--r-2) 0 0;
    background: transparent;
    color: var(--c-text-muted);
    font: inherit;
    font-weight: 500;
    cursor: pointer;
  }

  .tabs button[aria-selected='true'] {
    border-color: var(--c-line-strong);
    background: var(--c-surface);
    color: var(--c-text);
    font-weight: 600;
  }

  .data {
    display: flex;
    flex-direction: column;
    gap: var(--s-3);
    /* the table takes the height that is left, so it scrolls inside the page */
    height: calc(100vh - var(--topbar-h) - 15rem);
    min-height: 24rem;
  }

  .status {
    min-height: 1.5rem;
  }

  .split {
    display: grid;
    grid-template-columns: minmax(0, 13fr) minmax(16rem, 7fr);
    gap: var(--s-5);
    align-items: start;
  }

  .detail {
    position: sticky;
    top: var(--s-4);
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .c-missing {
    width: 6rem;
  }

  .c-distinct {
    width: 6.5rem;
  }

  .c-range {
    width: 11rem;
  }

  .c-shape {
    width: 7.5rem;
  }

  .pick {
    display: flex;
    flex-direction: column;
    width: 100%;
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .pick-name {
    overflow: hidden;
    font-weight: 600;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .pick-type {
    overflow: hidden;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .range {
    font-size: var(--fs-xs);
    /* a date range is two long timestamps: let it wrap rather than cut the end off */
    overflow-wrap: anywhere;
  }

  .top1 {
    display: block;
    overflow: hidden;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .correlation {
    margin-top: var(--s-6);
  }

  .correlation h2 {
    margin-bottom: var(--s-2);
  }

  .correlation p {
    margin-bottom: var(--s-3);
  }

  @media (max-width: 1100px) {
    .split {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
