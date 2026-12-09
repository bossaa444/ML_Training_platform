<script lang="ts" module>
  import type { FilterOp, RowFilter } from '#lib/api/datasets.js';

  export interface DraftFilter {
    id: number;
    column: string;
    op: FilterOp;
    value: string;
  }

  export const OPS: FilterOp[] = [
    'eq',
    'ne',
    'gt',
    'ge',
    'lt',
    'le',
    'contains',
    'is_null',
    'not_null'
  ];
  export const MAX_FILTERS = 10;

  export const needsValue = (op: FilterOp) => op !== 'is_null' && op !== 'not_null';

  /** The filters that are complete enough to send. A half-typed filter waits. */
  export function ready(drafts: DraftFilter[]): RowFilter[] {
    return drafts
      .filter((d) => d.column !== '' && (!needsValue(d.op) || d.value !== ''))
      .map((d) =>
        needsValue(d.op)
          ? { column: d.column, op: d.op, value: d.value }
          : { column: d.column, op: d.op }
      );
  }
</script>

<script lang="ts">
  import Icon from '#lib/components/Icon.svelte';
  import { t } from '#lib/i18n/index.svelte.js';

  let { columns, filters = $bindable() }: { columns: string[]; filters: DraftFilter[] } = $props();

  let nextId = 1;

  function add() {
    if (filters.length >= MAX_FILTERS) return;
    // one past the largest id in this list, so ids never repeat even for copied conditions
    const id = Math.max(0, nextId, ...filters.map((f) => f.id + 1));
    nextId = id + 1;
    filters.push({ id, column: columns[0] ?? '', op: 'eq', value: '' });
  }

  function remove(id: number) {
    const index = filters.findIndex((f) => f.id === id);
    if (index >= 0) filters.splice(index, 1);
  }
</script>

<section class="filters" aria-label={t('explore.filter.title')}>
  {#each filters as filter (filter.id)}
    <div class="row">
      <select aria-label={t('explore.filter.column')} bind:value={filter.column}>
        {#each columns as name (name)}
          <option value={name}>{name}</option>
        {/each}
      </select>
      <select aria-label={t('explore.filter.op')} bind:value={filter.op}>
        {#each OPS as op (op)}
          <option value={op}>{t(`explore.op.${op}`)}</option>
        {/each}
      </select>
      {#if needsValue(filter.op)}
        <input
          type="text"
          aria-label={t('explore.filter.value')}
          placeholder={t('explore.filter.value')}
          bind:value={filter.value}
        />
      {/if}
      <button
        type="button"
        class="btn icon"
        aria-label={t('explore.filter.remove')}
        title={t('explore.filter.remove')}
        onclick={() => remove(filter.id)}
      >
        <Icon name="close" size={16} />
      </button>
    </div>
  {/each}
  <div class="actions">
    <button
      type="button"
      class="btn"
      disabled={filters.length >= MAX_FILTERS || columns.length === 0}
      onclick={add}
    >
      <Icon name="plus" size={16} />
      {t('explore.filter.add')}
    </button>
    {#if filters.length > 0}
      <button type="button" class="btn" onclick={() => (filters.length = 0)}>
        {t('explore.filter.clear')}
      </button>
    {/if}
  </div>
</section>

<style>
  .filters {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    align-items: flex-start;
  }

  .row,
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
  }

  select,
  input {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  select {
    max-width: 14rem;
  }

  input {
    width: 14rem;
  }

  .icon {
    padding: 0 var(--s-3);
  }
</style>
