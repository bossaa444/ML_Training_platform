<script lang="ts">
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  let { labels, matrix }: { labels: string[]; matrix: number[][] } = $props();

  const tag = $derived(localeTag());
  // each row is shaded by its own total, so a rare class is as easy to read as a common one
  const share = (row: number, column: number) => {
    const total = matrix[row].reduce((a, b) => a + b, 0);
    return total ? matrix[row][column] / total : 0;
  };
</script>

<div class="scroll">
  <table class="grid" aria-label={t('result.confusion.title')}>
    <caption class="sr-only">{t('result.confusion.help')}</caption>
    <thead>
      <tr>
        <td class="corner"></td>
        <th scope="colgroup" colspan={labels.length} class="axis">
          {t('result.confusion.predicted')}
        </th>
      </tr>
      <tr>
        <th scope="col" class="axis">{t('result.confusion.actual')}</th>
        {#each labels as label (label)}
          <th scope="col" title={label}><span>{label}</span></th>
        {/each}
      </tr>
    </thead>
    <tbody>
      {#each labels as label, row (label)}
        <tr>
          <th scope="row" title={label}>{label}</th>
          {#each matrix[row] as count, column (column)}
            <td
              class:hit={row === column}
              style:background={`color-mix(in srgb, var(--${row === column ? 'c-info' : 'c-text'}) ${Math.round(share(row, column) * 55)}%, transparent)`}
            >
              {formatCount(count, tag)}
            </td>
          {/each}
        </tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .scroll {
    max-width: 100%;
    overflow: auto;
  }

  .grid {
    border-collapse: separate;
    border-spacing: 1px;
  }

  th {
    padding: var(--s-1) var(--s-2);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  th.axis {
    color: var(--c-text);
    text-align: center;
  }

  thead th span,
  tbody th {
    display: block;
    max-width: 9rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  tbody th {
    text-align: right;
  }

  td {
    min-width: 3.5rem;
    padding: var(--s-2) var(--s-2);
    border: 1px solid var(--c-line);
    text-align: right;
  }

  td.hit {
    border-color: var(--c-line-strong);
    font-weight: 600;
  }
</style>
