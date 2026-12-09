<script lang="ts">
  import type { ColumnProfile } from '#lib/api/datasets.js';
  import Histogram from '#lib/components/Histogram.svelte';
  import TopValues from '#lib/components/TopValues.svelte';
  import { formatStat, percentText } from '#lib/explore/columns.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  let { column, exact = true }: { column: ColumnProfile; exact?: boolean } = $props();

  const tag = $derived(localeTag());
  const numeric = $derived(column.kind === 'numeric');
  const stats = $derived<[string, string][]>([
    ['profile.stat.count', formatCount(column.count, tag)],
    [
      'profile.stat.nulls',
      `${formatCount(column.nulls, tag)} (${percentText(column.null_ratio, tag)})`
    ],
    ['profile.stat.distinct', formatCount(column.distinct, tag)],
    ['profile.stat.min', formatStat(column.min, tag)],
    ...(numeric
      ? ([
          ['profile.stat.q25', formatStat(column.q25, tag)],
          ['profile.stat.median', formatStat(column.median, tag)],
          ['profile.stat.q75', formatStat(column.q75, tag)]
        ] as [string, string][])
      : []),
    ['profile.stat.max', formatStat(column.max, tag)],
    ...(numeric
      ? ([
          ['profile.stat.mean', formatStat(column.mean, tag)],
          ['profile.stat.std', formatStat(column.std, tag)]
        ] as [string, string][])
      : [])
  ]);
  const hasRange = $derived(column.kind === 'numeric' || column.kind === 'temporal');
  const visible = $derived(
    stats.filter(([key]) => hasRange || (key !== 'profile.stat.min' && key !== 'profile.stat.max'))
  );
</script>

<div class="panel">
  <h3 title={column.name}>{column.name}</h3>
  <p class="meta">
    <span class="tag">{t(`profile.kind.${column.kind}`)}</span>
    <code>{column.type}</code>
  </p>

  <dl>
    {#each visible as [key, value] (key)}
      <dt>{t(key)}</dt>
      <dd>{value}</dd>
    {/each}
  </dl>
  {#if !exact}
    <p class="note">{t('profile.approx')}</p>
  {/if}

  {#if column.histogram}
    <h4>{t('profile.hist.title')}</h4>
    <Histogram
      histogram={column.histogram}
      height={110}
      label={t('profile.hist.alt', {
        column: column.name,
        bins: column.histogram.counts.length,
        min: formatStat(column.min, tag),
        max: formatStat(column.max, tag)
      })}
    />
    <p class="axis">
      <span>{formatStat(column.min, tag)}</span>
      <span>{formatStat(column.max, tag)}</span>
    </p>
  {:else if column.top && column.top.length > 0}
    <h4>{t('profile.top.title')}</h4>
    <TopValues top={column.top} total={column.count} />
  {/if}
</div>

<style>
  .panel {
    min-width: 0;
  }

  h3 {
    overflow: hidden;
    font-size: var(--fs-md);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  h4 {
    margin: var(--s-4) 0 var(--s-2);
    font-size: var(--fs-sm);
    font-weight: 600;
  }

  .meta {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    margin: var(--s-1) 0 var(--s-3);
    color: var(--c-text-muted);
  }

  .tag {
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-1);
    font-size: var(--fs-xs);
  }

  code {
    font-size: var(--fs-xs);
  }

  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: var(--s-1) var(--s-4);
    margin: 0;
  }

  dt {
    color: var(--c-text-muted);
  }

  dd {
    margin: 0;
    text-align: right;
  }

  .note {
    margin-top: var(--s-2);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .axis {
    display: flex;
    justify-content: space-between;
    margin-top: var(--s-1);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }
</style>
