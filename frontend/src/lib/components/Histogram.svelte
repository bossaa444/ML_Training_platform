<script lang="ts">
  import type { Histogram } from '#lib/api/datasets.js';

  let {
    histogram,
    label,
    height = 56
  }: { histogram: Histogram; label: string; height?: number } = $props();

  const peak = $derived(Math.max(1, ...histogram.counts));
  const bars = $derived(histogram.counts.length);
</script>

<svg
  class="histogram"
  role="img"
  aria-label={label}
  viewBox={`0 0 ${bars * 10} 100`}
  preserveAspectRatio="none"
  width="100%"
  {height}
>
  {#each histogram.counts as count, i (i)}
    {#if count > 0}
      {@const h = Math.max(3, (count / peak) * 100)}
      <rect x={i * 10 + 0.75} y={100 - h} width="8.5" height={h} />
    {/if}
  {/each}
  <line x1="0" y1="99.5" x2={bars * 10} y2="99.5" />
</svg>

<style>
  .histogram {
    display: block;
    overflow: visible;
  }

  rect {
    fill: var(--c-info);
  }

  line {
    stroke: var(--c-line-strong);
    stroke-width: 1;
    vector-effect: non-scaling-stroke;
  }
</style>
