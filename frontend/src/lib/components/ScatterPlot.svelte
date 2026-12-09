<script lang="ts">
  import { formatStat } from '#lib/explore/columns.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  let { actual, predicted }: { actual: number[]; predicted: number[] } = $props();

  const SIZE = 100;
  const low = $derived(Math.min(...actual, ...predicted));
  const high = $derived(Math.max(...actual, ...predicted));
  const span = $derived(high > low ? high - low : 1);
  const at = (value: number) => ((value - low) / span) * SIZE;
</script>

<figure>
  <svg viewBox={`-6 -4 ${SIZE + 10} ${SIZE + 14}`} role="img" aria-label={t('result.scatter.alt')}>
    <rect class="frame" x="0" y="0" width={SIZE} height={SIZE} />
    <line class="ideal" x1="0" y1={SIZE} x2={SIZE} y2="0" />
    {#each actual as x, i (i)}
      <circle cx={at(x)} cy={SIZE - at(predicted[i])} r="0.9" />
    {/each}
    <text x={SIZE / 2} y={SIZE + 9} text-anchor="middle">{t('result.scatter.actual')}</text>
    <text x="-3" y={SIZE / 2} text-anchor="middle" transform={`rotate(-90 -3 ${SIZE / 2})`}>
      {t('result.scatter.predicted')}
    </text>
  </svg>
  <figcaption>
    {formatStat(low, localeTag())} – {formatStat(high, localeTag())}
  </figcaption>
</figure>

<style>
  figure {
    margin: 0;
  }

  svg {
    display: block;
    width: 100%;
    max-width: 26rem;
    height: auto;
  }

  .frame {
    fill: var(--c-surface);
    stroke: var(--c-line-strong);
    stroke-width: 0.5;
  }

  .ideal {
    stroke: var(--c-line-strong);
    stroke-dasharray: 3 3;
    stroke-width: 0.6;
  }

  circle {
    fill: var(--c-info);
    fill-opacity: 0.45;
  }

  text {
    fill: var(--c-text-muted);
    font-size: 4.5px;
  }

  figcaption {
    margin-top: var(--s-1);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }
</style>
