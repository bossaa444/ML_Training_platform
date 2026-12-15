<script lang="ts">
  import { onMount } from 'svelte';
  import { ApiError } from '#lib/api/client.js';
  import { listImageFolders, type ImageFolder } from '#lib/api/datasets.js';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import { t } from '#lib/i18n/index.svelte.js';

  let { onselect }: { onselect: (folder: ImageFolder | null) => void } = $props();

  let folders = $state<ImageFolder[]>([]);
  let loading = $state(true);
  let failed = $state(false);
  let chosen = $state('');

  /** Folders grouped by the allowed location they sit in. */
  const groups = $derived.by(() => {
    const roots = [...new Set(folders.map((folder) => folder.root))];
    return roots.map((root) => ({
      root,
      entries: folders
        .map((folder, index) => ({ folder, index }))
        .filter((entry) => entry.folder.root === root)
    }));
  });

  async function load() {
    loading = true;
    failed = false;
    try {
      folders = await listImageFolders();
    } catch (error) {
      // 403: the user cannot edit anywhere, which is the same as having no folder to offer
      if (error instanceof ApiError && error.status === 403) folders = [];
      else failed = true;
    } finally {
      loading = false;
    }
  }

  function pick(event: Event) {
    chosen = (event.currentTarget as HTMLSelectElement).value;
    onselect(chosen === '' ? null : (folders[Number(chosen)] ?? null));
  }

  onMount(() => void load());
</script>

<div class="picker">
  {#if loading}
    <p class="muted" role="status">{t('images.folder.loading')}</p>
  {:else if failed}
    <p class="problem" role="alert">
      <Icon name="alert" size={16} />
      <span>{t('images.folder.loadError')}</span>
      <button type="button" class="btn small" onclick={() => load()}>{t('api.retry')}</button>
    </p>
  {:else if folders.length === 0}
    <EmptyState
      icon="datasets"
      title={t('images.folder.empty.title')}
      body={t('images.folder.empty.body')}
    />
  {:else}
    <label>
      <span>{t('images.folder.path')}</span>
      <select value={chosen} onchange={pick}>
        <option value="">{t('images.folder.choose')}</option>
        {#each groups as group (group.root)}
          <optgroup label={`${t('images.folder.root')} ${group.root}`}>
            {#each group.entries as entry (entry.index)}
              <option value={String(entry.index)}>{entry.folder.path || '/'}</option>
            {/each}
          </optgroup>
        {/each}
      </select>
    </label>
  {/if}
</div>

<style>
  label {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    max-width: 32rem;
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

  .muted {
    color: var(--c-text-muted);
  }

  .problem {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--s-2);
    color: var(--c-err);
  }

  .small {
    min-height: 1.75rem;
    padding: 0 var(--s-3);
  }
</style>
