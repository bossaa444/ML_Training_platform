<script lang="ts">
  import type { RocCurve } from '#lib/api/training.js';
  import { t } from '#lib/i18n/index.svelte.js';

  let { curves }: { curves: RocCurve[] } = $props();

  const COLORS = ['blue', 'orange', 'green', 'red', 'teal', 'brown', 'grey', 'yellow'];
  const SIZE = 100;

  const points = (curve: RocCurve) =>
    curve.fpr.map((x, i) => `${x * SIZE},${SIZE - curve.tpr[i] * SIZE}`).join(' ');
  const auc = (value: number | null) => (value === null ? '–' : value.toFixed(3));
</script>

<figure>
  <svg
    viewBox={`-6 -4 ${SIZE + 10} ${SIZE + 14}`}
    role="img"
    aria-label={t('result.roc.alt', { count: curves.length })}
  >
    <rect class="frame" x="0" y="0" width={SIZE} height={SIZE} />
    <line class="chance" x1="0" y1={SIZE} x2={SIZE} y2="0" />
    {#each curves as curve, i (curve.label)}
      <polyline
        class="curve"
        style:stroke={`var(--band-${COLORS[i % COLORS.length]})`}
        points={points(curve)}
      />
    {/each}
    <text x={SIZE / 2} y={SIZE + 9} text-anchor="middle">{t('result.roc.fpr')}</text>
    <text x="-3" y={SIZE / 2} text-anchor="middle" transform={`rotate(-90 -3 ${SIZE / 2})`}>
      {t('result.roc.tpr')}
    </text>
  </svg>
  <figcaption>
    <ul class="legend">
      {#each curves as curve, i (curve.label)}
        <li>
          <i style:background={`var(--band-${COLORS[i % COLORS.length]})`}></i>
          <span class="name" title={curve.label}>{curve.label}</span>
          <span class="auc">AUC {auc(curve.auc)}</span>
        </li>
      {/each}
    </ul>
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

  .chance {
    stroke: var(--c-line-strong);
    stroke-dasharray: 3 3;
    stroke-width: 0.6;
  }

  .curve {
    fill: none;
    stroke-width: 1.4;
    stroke-linejoin: round;
  }

  text {
    fill: var(--c-text-muted);
    font-size: 4.5px;
  }

  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-1) var(--s-4);
    margin: var(--s-2) 0 0;
    padding: 0;
    list-style: none;
  }

  .legend li {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    min-width: 0;
  }

  .legend i {
    width: 14px;
    height: 4px;
    flex: none;
  }

  .name {
    max-width: 10rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .auc {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }
</style>
