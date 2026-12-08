<script lang="ts">
  import type { Snippet } from 'svelte';
  import Icon, { type IconName } from './Icon.svelte';

  let {
    icon,
    title,
    body,
    children
  }: { icon: IconName; title: string; body: string; children?: Snippet } = $props();
</script>

<div class="empty">
  <span class="mark"><Icon name={icon} size={28} /></span>
  <h2>{title}</h2>
  <p class="measure">{body}</p>
  {#if children}<div class="actions">{@render children()}</div>{/if}
</div>

<style>
  .empty {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--s-2);
    padding: var(--s-6) var(--s-5);
    border: 1px dashed var(--c-line-strong);
    border-radius: var(--r-2);
    color: var(--c-text-muted);
  }

  .mark {
    color: var(--c-text-faint);
  }

  h2 {
    color: var(--c-text);
  }

  .actions {
    margin-top: var(--s-2);
  }
</style>
