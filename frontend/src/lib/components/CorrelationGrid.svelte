<script lang="ts">
  import type { Correlation } from '#lib/api/datasets.js';
  import { t } from '#lib/i18n/index.svelte.js';

  let { correlation }: { correlation: Correlation } = $props();

  /** With few columns each cell has room for its number; with many it moves to the tooltip. */
  const showNumbers = $derived(correlation.columns.length <= 12);

  function text(value: number | null): string {
    if (value === null) return '–';
    const fixed = value.toFixed(2);
    return fixed === '-0.00' ? '0.00' : fixed; // a tiny negative is still "no relationship"
  }

  function fill(value: number | null): string {
    if (value === null) return 'transparent';
    const side = value >= 0 ? 'var(--band-blue)' : 'var(--band-orange)';
    return `color-mix(in srgb, ${side} ${Math.round(Math.abs(value) * 70)}%, transparent)`;
  }
</script>

<div class="scroll">
  <table class="grid">
    <thead>
      <tr>
        <td class="corner"></td>
        {#each correlation.columns as name (name)}
          <th scope="col" title={name}><span>{name}</span></th>
        {/each}
      </tr>
    </thead>
    <tbody>
      {#each correlation.columns as row, i (row)}
        <tr>
          <th scope="row" title={row}>{row}</th>
          {#each correlation.matrix[i] as value, j (j)}
            <td
              style:background={fill(value)}
              title={t('profile.corr.cell', {
                row,
                column: correlation.columns[j],
                value: text(value)
              })}
              class:diagonal={i === j}
            >
              <span class:sr-only={!showNumbers}>{text(value)}</span>
            </td>
          {/each}
        </tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .scroll {
    overflow: auto;
    max-width: 100%;
  }

  .grid {
    border-collapse: separate;
    border-spacing: 1px;
    font-size: var(--fs-xs);
  }

  th {
    font-weight: 500;
    color: var(--c-text-muted);
  }

  thead th {
    height: 7rem;
    max-width: 1.75rem;
    vertical-align: bottom;
  }

  thead th span {
    display: inline-block;
    max-height: 7rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    writing-mode: vertical-rl;
  }

  tbody th {
    max-width: 10rem;
    padding-right: var(--s-2);
    overflow: hidden;
    text-align: right;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  td {
    min-width: 1.75rem;
    height: 1.75rem;
    padding: 0 var(--s-1);
    border: 1px solid var(--c-line);
    text-align: center;
  }

  td.corner {
    border: 0;
  }

  td.diagonal {
    border-color: var(--c-line-strong);
  }
</style>
