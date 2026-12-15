<script module lang="ts">
  export type ImportChoice = 'table' | 'zip' | 'folder';
</script>

<script lang="ts">
  import Icon from '#lib/components/Icon.svelte';
  import { t } from '#lib/i18n/index.svelte.js';

  let { onchoose }: { onchoose: (choice: ImportChoice) => void } = $props();

  let open = $state(false);

  const choices: { id: ImportChoice; label: string }[] = $derived([
    { id: 'table', label: t('datasets.import.table') },
    { id: 'zip', label: t('datasets.import.imagesZip') },
    { id: 'folder', label: t('datasets.import.imagesFolder') }
  ]);

  function pick(choice: ImportChoice) {
    open = false;
    onchoose(choice);
  }
</script>

<svelte:window onkeydown={(event) => event.key === 'Escape' && (open = false)} />

<div class="menu">
  <button
    type="button"
    class="btn btn-primary"
    aria-expanded={open}
    aria-controls="import-choices"
    onclick={() => (open = !open)}
  >
    <Icon name="upload" size={18} />
    {t('datasets.import')}
  </button>
  {#if open}
    <ul id="import-choices" aria-label={t('datasets.import.choose')}>
      {#each choices as choice (choice.id)}
        <li>
          <button type="button" onclick={() => pick(choice.id)}>{choice.label}</button>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .menu {
    position: relative;
  }

  ul {
    position: absolute;
    top: calc(100% + var(--s-1));
    right: 0;
    z-index: 10;
    min-width: 16rem;
    margin: 0;
    padding: var(--s-1);
    list-style: none;
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
  }

  li button {
    width: 100%;
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 0;
    border-radius: var(--r-2);
    background: transparent;
    color: var(--c-text);
    font: inherit;
    text-align: start;
    cursor: pointer;
  }

  li button:hover {
    background: var(--c-ground);
  }
</style>
