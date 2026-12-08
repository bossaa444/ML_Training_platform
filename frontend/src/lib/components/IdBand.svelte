<script lang="ts">
  import { bandsFor, formatId, type IdKind } from '#lib/idcode.js';

  let { kind, n, name = undefined }: { kind: IdKind; n: number; name?: string } = $props();

  const bands = $derived(bandsFor(n));
  const label = $derived(formatId(kind, n));
</script>

<span class="id">
  <span class="bands" aria-hidden="true">
    {#each bands as color, i (i)}
      <i style:background={`var(--band-${color})`}></i>
    {/each}
  </span>
  <span class="code">{label}</span>
  {#if name}<span class="name" title={name}>{name}</span>{/if}
</span>

<style>
  .id {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    min-width: 0;
    max-width: 100%;
  }

  .bands {
    display: inline-flex;
    gap: 1px;
    flex: none;
  }

  .bands i {
    display: block;
    width: 6px;
    height: 16px;
    box-shadow: inset 0 0 0 1px rgb(20 32 43 / 0.3);
  }

  .code {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
    white-space: nowrap;
  }

  .name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
