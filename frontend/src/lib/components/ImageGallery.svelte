<script lang="ts">
  import { untrack } from 'svelte';
  import { getRows, imageUrl, type ImageClassCount } from '#lib/api/datasets.js';
  import Icon from '#lib/components/Icon.svelte';
  import { messageFor, toErrorInfo, type ErrorInfo } from '#lib/errors.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  const PAGE_SIZE = 48;

  interface Item {
    path: string;
    label: string | null;
  }

  let {
    datasetId,
    version,
    classes,
    labeled
  }: {
    datasetId: number;
    version: number;
    classes: ImageClassCount[];
    labeled: boolean;
  } = $props();

  const tag = $derived(localeTag());
  const sorted = $derived(
    [...classes].sort((a, b) => a.label.localeCompare(b.label, tag, { numeric: true }))
  );

  let label = $state('');
  let items = $state<Item[]>([]);
  let total = $state<number | null>(null);
  let loading = $state(false);
  let error = $state<ErrorInfo | null>(null);
  let broken = $state<Record<string, boolean>>({});
  let opened = $state<Item | null>(null);
  let opener: HTMLElement | null = null;
  let closeButton = $state<HTMLButtonElement>();

  let generation = 0;
  let controller: AbortController | null = null;

  async function fetchPage(offset: number) {
    const mine = ++generation;
    controller?.abort();
    controller = new AbortController();
    loading = true;
    error = null;
    try {
      const page = await getRows(datasetId, version, {
        offset,
        limit: PAGE_SIZE,
        filters: labeled && label ? [{ column: 'label', op: 'eq', value: label }] : [],
        signal: controller.signal
      });
      if (mine !== generation) return;
      const pathAt = Math.max(0, page.columns.indexOf('path'));
      const labelAt = page.columns.indexOf('label');
      const fresh = page.rows.map((row) => ({
        path: String(row[pathAt]),
        label: labelAt >= 0 && row[labelAt] != null ? String(row[labelAt]) : null
      }));
      items = offset === 0 ? fresh : [...items, ...fresh];
      total = page.total;
    } catch (failure) {
      if (mine !== generation) return;
      error = toErrorInfo(failure);
    } finally {
      if (mine === generation) loading = false;
    }
  }

  // A different dataset, version or class starts again from the first page.
  $effect(() => {
    void datasetId;
    void version;
    void label;
    untrack(() => {
      items = [];
      total = null;
      broken = {};
      void fetchPage(0);
    });
    return () => controller?.abort();
  });

  const nameOf = (path: string) => path.split('/').pop() ?? path;
  const altOf = (item: Item) =>
    item.label != null
      ? t('images.gallery.alt', { name: nameOf(item.path), label: item.label })
      : nameOf(item.path);

  function open(item: Item, event: MouseEvent) {
    opener = event.currentTarget as HTMLElement;
    opened = item;
  }

  function close() {
    opened = null;
    opener?.focus();
    opener = null;
  }

  $effect(() => {
    if (opened) closeButton?.focus();
  });

  function onKey(event: KeyboardEvent) {
    if (opened && event.key === 'Escape') {
      event.preventDefault();
      close();
    }
  }
</script>

<svelte:window onkeydown={onKey} />

<section class="gallery" aria-label={t('images.gallery')}>
  <div class="bar">
    {#if labeled}
      <label class="filter">
        <span>{t('images.filter.class')}</span>
        <select bind:value={label}>
          <option value="">{t('images.filter.all')}</option>
          {#each sorted as item (item.label)}
            <option value={item.label}>{item.label} ({formatCount(item.count, tag)})</option>
          {/each}
        </select>
      </label>
    {/if}
    <p class="muted status" role="status">
      {#if total === null && !error}
        {t('explore.grid.loading')}
      {:else if total !== null && total > 0}
        {t('explore.grid.range', {
          from: formatCount(1, tag),
          to: formatCount(items.length, tag),
          total: formatCount(total, tag)
        })}
      {/if}
    </p>
  </div>

  {#if error}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {messageFor(error)}
      <button type="button" class="btn" onclick={() => fetchPage(items.length)}>
        {t('api.retry')}
      </button>
    </p>
  {/if}

  {#if total === 0}
    <p class="muted">{t('images.gallery.empty')}</p>
  {:else}
    <ul class="grid">
      {#each items as item (item.path)}
        <li>
          <button
            type="button"
            class="tile"
            title={t('images.gallery.open')}
            aria-label={`${t('images.gallery.open')}: ${altOf(item)}`}
            onclick={(event) => open(item, event)}
          >
            <span class="box">
              {#if broken[item.path]}
                <span class="missing" role="img" aria-label={altOf(item)}>
                  <Icon name="alert" size={20} />
                </span>
              {:else}
                <img
                  loading="lazy"
                  src={imageUrl(datasetId, version, item.path, 'thumb')}
                  alt={altOf(item)}
                  onerror={() => (broken[item.path] = true)}
                />
              {/if}
            </span>
            {#if item.label != null}
              <span class="caption" title={item.label}>{item.label}</span>
            {/if}
          </button>
        </li>
      {/each}
    </ul>
  {/if}

  {#if total !== null && items.length < total && !error}
    <button
      type="button"
      class="btn more"
      disabled={loading}
      onclick={() => fetchPage(items.length)}
    >
      {t('images.gallery.more')}
    </button>
  {/if}
</section>

{#if opened}
  <!-- svelte-ignore a11y_click_events_have_key_events -->
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="backdrop" onclick={(event) => event.target === event.currentTarget && close()}>
    <div class="lightbox" role="dialog" aria-modal="true" aria-label={altOf(opened)}>
      <button
        type="button"
        class="btn close"
        bind:this={closeButton}
        aria-label={t('datasets.upload.dismiss')}
        onclick={close}
      >
        <Icon name="close" size={18} />
      </button>
      <img src={imageUrl(datasetId, version, opened.path, 'full')} alt={altOf(opened)} />
      <p class="caption-full">
        {#if opened.label != null}<strong>{opened.label}</strong> ·
        {/if}{opened.path}
      </p>
    </div>
  </div>
{/if}

<style>
  .gallery {
    display: flex;
    flex-direction: column;
    gap: var(--s-3);
  }

  .bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-4);
  }

  .filter {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    color: var(--c-text-muted);
  }

  .filter select {
    min-height: 2.25rem;
    max-width: 20rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .muted {
    color: var(--c-text-muted);
  }

  .status {
    min-height: 1.5rem;
  }

  .problem {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-3);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(8rem, 1fr));
    gap: var(--s-3);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .tile {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    width: 100%;
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .box {
    display: block;
    aspect-ratio: 1;
    overflow: hidden;
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .tile:hover .box {
    border-color: var(--c-line-strong);
  }

  .box img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }

  .missing {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    height: 100%;
    color: var(--c-text-faint);
  }

  .caption {
    overflow: hidden;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .more {
    align-self: center;
  }

  .backdrop {
    position: fixed;
    inset: 0;
    z-index: 50;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: var(--s-4);
    background: rgb(0 0 0 / 0.7);
  }

  .lightbox {
    position: relative;
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    max-width: min(96vw, 60rem);
    max-height: 94vh;
    padding: var(--s-3);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
  }

  .lightbox img {
    max-width: 100%;
    max-height: calc(94vh - 6rem);
    object-fit: contain;
    margin: 0 auto;
  }

  .close {
    align-self: flex-end;
  }

  .caption-full {
    overflow: hidden;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
