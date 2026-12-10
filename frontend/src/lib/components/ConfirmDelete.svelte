<script lang="ts">
  import Icon from '#lib/components/Icon.svelte';
  import { t } from '#lib/i18n/index.svelte.js';

  let {
    label,
    warning,
    onconfirm,
    busy = false
  }: { label: string; warning: string; onconfirm: () => void; busy?: boolean } = $props();

  let asking = $state(false);
</script>

{#if asking}
  <div class="ask" role="alert">
    <p class="warn">
      <Icon name="alert" size={16} />
      {warning}
    </p>
    <div class="buttons">
      <button type="button" class="btn danger" disabled={busy} onclick={onconfirm}>
        {t('delete.yes')}
      </button>
      <button type="button" class="btn" onclick={() => (asking = false)}>{t('jobs.cancel')}</button>
    </div>
  </div>
{:else}
  <button type="button" class="btn" onclick={() => (asking = true)}>
    <Icon name="trash" size={16} />
    {label}
  </button>
{/if}

<style>
  .ask {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    max-width: 36rem;
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-warn);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .warn {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    color: var(--c-warn);
  }

  .buttons {
    display: flex;
    gap: var(--s-2);
  }

  .danger {
    border-color: var(--c-err);
    color: var(--c-err);
  }
</style>
