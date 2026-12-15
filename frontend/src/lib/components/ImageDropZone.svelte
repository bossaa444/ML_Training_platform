<script lang="ts">
  import Icon from '#lib/components/Icon.svelte';
  import { t } from '#lib/i18n/index.svelte.js';
  import { IMAGE_ACCEPT } from '#lib/images.js';

  let {
    onfile,
    hasFile = false,
    disabled = false
  }: { onfile: (file: File) => void; hasFile?: boolean; disabled?: boolean } = $props();

  let input = $state<HTMLInputElement>();
  let over = $state(false);

  function pick(files: FileList | null | undefined) {
    const file = files?.[0];
    if (file && !disabled) onfile(file);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    over = false;
    pick(event.dataTransfer?.files);
  }
</script>

<div
  class="zone"
  class:over
  role="presentation"
  ondragover={(event) => {
    event.preventDefault();
    if (!disabled) over = true;
  }}
  ondragleave={() => (over = false)}
  ondrop={drop}
>
  <Icon name="upload" size={24} />
  <p class="lead">{over ? t('images.predict.dropActive') : t('images.predict.drop')}</p>
  <button type="button" class="btn" {disabled} onclick={() => input?.click()}>
    {hasFile ? t('images.predict.change') : t('images.predict.choose')}
  </button>
  <p class="hint">{t('images.predict.paste')}</p>
  <input
    bind:this={input}
    class="sr-only"
    type="file"
    accept={IMAGE_ACCEPT}
    tabindex="-1"
    aria-label={t('images.predict.choose')}
    onchange={(event) => {
      pick(event.currentTarget.files);
      event.currentTarget.value = '';
    }}
  />
</div>

<style>
  .zone {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: var(--s-2);
    padding: var(--s-5) var(--s-4);
    border: 2px dashed var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface);
    color: var(--c-text-muted);
    text-align: center;
  }

  .zone.over {
    border-color: var(--c-info);
    background: var(--c-info-tint);
    color: var(--c-info);
  }

  .lead {
    margin: 0;
    color: var(--c-text);
  }

  .hint {
    margin: 0;
    font-size: var(--fs-sm);
  }
</style>
