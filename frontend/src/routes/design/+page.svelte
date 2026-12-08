<script lang="ts">
  import IdBand from '#lib/components/IdBand.svelte';
  import { t } from '#lib/i18n/index.svelte.js';

  // Synthetic sample data for the design preview only. Not real datasets or runs.
  const rows = [
    {
      kind: 'DS',
      n: 14,
      name: 'press_line_3_sensors_2026-11.csv',
      rows: 48_203_117,
      size: '9.4 GB',
      owner: 'Somchai'
    },
    {
      kind: 'DS',
      n: 15,
      name: 'weld_inspection_results.csv',
      rows: 1_204_551,
      size: '312 MB',
      owner: 'Wei'
    },
    {
      kind: 'RUN',
      n: 231,
      name: 'xgboost / weld defect',
      rows: 1_204_551,
      size: '41 MB',
      owner: 'Wei'
    },
    {
      kind: 'JOB',
      n: 5,
      name: 'a very long dataset name that must truncate instead of breaking the table layout.csv',
      rows: 9_800,
      size: '2.1 MB',
      owner: 'Nok'
    }
  ] as const;

  let selected = $state(1);
</script>

<h1>{t('design.title')}</h1>
<p class="note measure">{t('design.synthetic')}</p>

<section>
  <h2>{t('design.bands')}</h2>
  <p class="note measure">{t('design.bands.note')}</p>

  <table class="table fixed">
    <colgroup>
      <col />
      <col class="col-num" />
      <col class="col-num" />
      <col class="col-owner" />
    </colgroup>
    <thead>
      <tr>
        <th>{t('col.name')}</th>
        <th class="num">{t('col.rows')}</th>
        <th class="num">{t('col.size')}</th>
        <th>{t('col.owner')}</th>
      </tr>
    </thead>
    <tbody>
      {#each rows as row, i (row.n)}
        <tr aria-selected={selected === i}>
          <td class="id-cell">
            <button type="button" class="row-btn" onclick={() => (selected = i)}>
              <IdBand kind={row.kind} n={row.n} name={row.name} />
            </button>
          </td>
          <td class="num">{row.rows.toLocaleString('en-US')}</td>
          <td class="num">{row.size}</td>
          <td>{row.owner}</td>
        </tr>
      {/each}
    </tbody>
  </table>
</section>

<style>
  .note {
    margin: var(--s-2) 0 var(--s-4);
    color: var(--c-text-muted);
  }

  section {
    margin-top: var(--s-5);
  }

  .col-num {
    width: 8.5rem;
  }

  .col-owner {
    width: 7rem;
  }

  .row-btn {
    display: block;
    width: 100%;
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
</style>
