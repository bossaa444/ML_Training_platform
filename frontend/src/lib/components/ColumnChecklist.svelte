<script lang="ts">
  import type { Column } from '#lib/api/datasets.js';

  let {
    columns,
    selected = $bindable(),
    label
  }: { columns: Column[]; selected: string[]; label: string } = $props();
</script>

<fieldset class="list">
  <legend class="sr-only">{label}</legend>
  {#each columns as column (column.name)}
    <label class="item">
      <input type="checkbox" value={column.name} bind:group={selected} />
      <span class="name" title={column.name}>{column.name}</span>
      <span class="type">{column.type}</span>
    </label>
  {/each}
</fieldset>

<style>
  .list {
    max-height: 14rem;
    margin: 0;
    padding: var(--s-1);
    overflow: auto;
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
  }

  .item {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    padding: var(--s-1) var(--s-2);
    border-radius: var(--r-1);
    cursor: pointer;
  }

  .item:hover {
    background: var(--c-ground);
  }

  .name {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .type {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }
</style>
