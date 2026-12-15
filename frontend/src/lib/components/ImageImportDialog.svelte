<script lang="ts">
  import { ApiError } from '#lib/api/client.js';
  import {
    importImageFolder,
    isAbort,
    isZipName,
    uploadImagesZip,
    type ImageFolder
  } from '#lib/api/datasets.js';
  import FolderPicker from '#lib/components/FolderPicker.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import { describeError } from '#lib/errors.js';
  import { formatBytes } from '#lib/format.js';
  import { ZIP_ACCEPT } from '#lib/images.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { projects } from '#lib/projects.svelte.js';

  let {
    mode,
    file = $bindable(null),
    onclose,
    ondone
  }: {
    mode: 'zip' | 'folder';
    /** The chosen zip. The page sets it when a zip is dropped on it. */
    file?: File | null;
    onclose: () => void;
    ondone: () => void;
  } = $props();

  let name = $state('');
  let nameTouched = false;
  let folder = $state<ImageFolder | null>(null);
  let input = $state<HTMLInputElement | null>(null);
  let busy = $state(false);
  let loaded = $state(0);
  let problem = $state<string | null>(null);
  let controller: AbortController | null = null;

  const stem = (value: string) => value.replace(/\.[^./\\]+$/, '');
  const lastSegment = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() ?? '';

  // the name follows the file (or folder) until the user types their own
  $effect(() => {
    if (nameTouched) return;
    if (mode === 'zip') name = file ? stem(file.name) : '';
    else name = folder ? lastSegment(folder.path) : '';
  });

  $effect(() => {
    // a dropped file that is not a zip is refused here, whatever put it in `file`
    if (mode === 'zip' && file && !isZipName(file.name)) {
      problem = t('images.import.notZip');
      file = null;
    }
  });

  function choose(event: Event) {
    const target = event.currentTarget as HTMLInputElement;
    const picked = target.files?.[0] ?? null;
    target.value = '';
    problem = null;
    if (picked && !isZipName(picked.name)) {
      problem = t('images.import.notZip');
      return;
    }
    file = picked;
  }

  const percentSent = $derived(
    file && file.size ? Math.min(99, Math.round((loaded / file.size) * 100)) : 0
  );
  const ready = $derived(mode === 'zip' ? file !== null : folder !== null);

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (busy || !ready) return;
    problem = null;
    busy = true;
    loaded = 0;
    try {
      if (projects.current === null) throw new ApiError(422, 'project.required');
      const projectId = projects.current;
      const dataset = name.trim();
      if (mode === 'zip' && file) {
        controller = new AbortController();
        await uploadImagesZip(file, {
          projectId,
          name: dataset || undefined,
          signal: controller.signal,
          onProgress: (sent) => {
            loaded = sent;
          }
        });
      } else if (folder) {
        await importImageFolder({ projectId, name: dataset, root: folder.root, path: folder.path });
      }
      ondone();
    } catch (error) {
      if (!isAbort(error)) problem = describeError(error);
    } finally {
      busy = false;
      controller = null;
    }
  }

  function cancel() {
    if (busy && controller) controller.abort();
    else onclose();
  }
</script>

<form class="panel" onsubmit={submit} aria-label={t('images.import.title')}>
  <div class="top">
    <h2>
      {mode === 'zip' ? t('datasets.import.imagesZip') : t('datasets.import.imagesFolder')}
    </h2>
    <button type="button" class="btn small" onclick={cancel}>{t('images.import.cancel')}</button>
  </div>

  <div class="layout">
    <h3>{t('images.import.layout.title')}</h3>
    <p class="measure">{t('images.import.layout.body')}</p>
    <p class="measure muted">{t('images.import.layout.flat')}</p>
    <p class="measure muted">{t('images.import.limits')}</p>
  </div>

  {#if mode === 'zip'}
    <div class="row">
      <input bind:this={input} type="file" accept={ZIP_ACCEPT} hidden onchange={choose} />
      <button type="button" class="btn" disabled={busy} onclick={() => input?.click()}>
        <Icon name="upload" size={16} />
        {t('images.import.zip.choose')}
      </button>
      {#if file}
        <span class="file-name">{file.name}</span>
        <span class="muted">{formatBytes(file.size, localeTag())}</span>
      {:else}
        <span class="muted">{t('images.import.zip.drop')}</span>
      {/if}
    </div>
  {:else}
    <FolderPicker onselect={(picked) => (folder = picked)} />
  {/if}

  <label class="field">
    <span>{t('images.import.name')}</span>
    <input
      type="text"
      value={name}
      disabled={busy}
      oninput={(event) => {
        nameTouched = true;
        name = event.currentTarget.value;
      }}
    />
    <span class="muted help">{t('images.import.name.help')}</span>
  </label>

  {#if busy && mode === 'zip'}
    <ProgressBar value={percentSent} label={t('images.import.sending', { percent: percentSent })} />
    <p class="muted" role="status">{t('images.import.sending', { percent: percentSent })}</p>
  {/if}

  {#if problem}
    <p class="problem" role="alert">
      <Icon name="alert" size={16} />
      <span>{problem}</span>
    </p>
  {/if}

  <div class="row">
    <button type="submit" class="btn btn-primary" disabled={busy || !ready}>
      {busy ? t('images.import.submitting') : t('images.import.submit')}
    </button>
  </div>
</form>

<style>
  .panel {
    display: flex;
    flex-direction: column;
    gap: var(--s-3);
    margin-bottom: var(--s-5);
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-3);
  }

  .layout {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
  }

  .row {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--s-3);
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    max-width: 32rem;
  }

  .field input {
    min-height: 2rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .help {
    font-size: var(--fs-xs);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .file-name {
    font-weight: 600;
    overflow-wrap: anywhere;
  }

  .problem {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    color: var(--c-err);
  }

  .problem :global(svg) {
    flex-shrink: 0;
  }

  .small {
    min-height: 1.75rem;
    padding: 0 var(--s-3);
  }
</style>
