<script lang="ts">
  import type { Column } from '#lib/api/datasets.js';
  import { cellDisplay, cellText, kindOfType } from '#lib/explore/columns.js';
  import { t } from '#lib/i18n/index.svelte.js';

  let { columns, rows, label }: { columns: Column[]; rows: unknown[][]; label: string } = $props();

  const numeric = $derived(columns.map((c) => kindOfType(c.type) === 'numeric'));
</script>

<!-- A scrollable area must be reachable by keyboard, or its content cannot be scrolled without a mouse. -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div class="scroll" tabindex="0" role="region" aria-label={label}>
  <table class="table preview">
    <thead>
      <tr>
        <th class="index" scope="col">{t('explore.grid.row')}</th>
        {#each columns as column, i (column.name)}
          <th scope="col" class:num={numeric[i]} title={`${column.name} · ${column.type}`}>
            <span class="name">{column.name}</span>
          </th>
        {/each}
      </tr>
    </thead>
    <tbody>
      {#each rows as row, r (r)}
        <tr>
          <td class="index">{r + 1}</td>
          {#each columns as column, c (column.name)}
            <td class:num={numeric[c]}>
              {#if row[c] === null || row[c] === undefined}
                <span class="null">{t('explore.null')}</span>
              {:else}
                <span class="text" title={cellText(row[c])}>
                  {cellDisplay(row[c], column.type)}
                </span>
              {/if}
            </td>
          {/each}
        </tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .scroll {
    max-height: 100%;
    overflow: auto;
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .preview {
    min-width: 100%;
    width: max-content;
  }

  .preview th {
    position: sticky;
    top: 0;
    z-index: 1;
    background: var(--c-surface);
  }

  .preview td,
  .preview th {
    max-width: 16rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .index {
    position: sticky;
    left: 0;
    z-index: 2;
    background: var(--c-surface);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    text-align: right;
  }

  .preview th.index {
    z-index: 3;
  }

  .null {
    color: var(--c-text-faint);
    font-style: italic;
  }
</style>
