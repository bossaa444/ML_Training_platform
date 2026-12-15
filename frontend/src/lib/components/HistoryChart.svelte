<script lang="ts">
  import type { HistoryPoint } from '#lib/api/training.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  let { history, bestEpoch = null }: { history: HistoryPoint[]; bestEpoch?: number | null } =
    $props();

  type Key = 'train_loss' | 'val_loss' | 'train_acc' | 'val_acc';
  type Panel = { id: 'loss' | 'acc'; title: string; keys: Key[] };

  const W = 200;
  const H = 110;
  const LEFT = 26;
  const RIGHT = 6;
  const TOP = 6;
  const BOTTOM = 22;
  const COLOR: Record<Key, string> = {
    train_loss: 'blue',
    val_loss: 'orange',
    train_acc: 'blue',
    val_acc: 'orange'
  };

  const tag = $derived(localeTag());
  const rows = $derived([...history].sort((a, b) => a.epoch - b.epoch));
  const valueOf = (row: HistoryPoint, key: Key): number | null => {
    const v = row[key];
    return typeof v === 'number' && Number.isFinite(v) ? v : null;
  };
  // a series with no number at all (no checking rows) is left out
  const has = (key: Key) => rows.some((row) => valueOf(row, key) !== null);

  const panels = $derived<Panel[]>(
    (
      [
        { id: 'loss', title: t('run.images.history.loss'), keys: ['train_loss', 'val_loss'] },
        { id: 'acc', title: t('run.images.history.accuracy'), keys: ['train_acc', 'val_acc'] }
      ] as Panel[]
    )
      .map((p) => ({ ...p, keys: p.keys.filter(has) }))
      .filter((p) => p.keys.length > 0)
  );

  const first = $derived(rows[0]?.epoch ?? 0);
  const last = $derived(rows[rows.length - 1]?.epoch ?? 0);
  const x = (epoch: number) =>
    last === first
      ? LEFT + (W - LEFT - RIGHT) / 2
      : LEFT + ((epoch - first) / (last - first)) * (W - LEFT - RIGHT);

  const ticks = $derived.by(() => {
    const step = Math.max(1, Math.ceil(rows.length / 10));
    return rows.filter((_, i) => i % step === 0).map((r) => r.epoch);
  });

  function top(panel: Panel): number {
    if (panel.id === 'acc') return 1;
    const all = panel.keys.flatMap((k) => rows.map((r) => valueOf(r, k) ?? 0));
    const max = Math.max(...all, 0);
    return max > 0 ? max : 1;
  }

  const y = (value: number, max: number) => TOP + (1 - value / max) * (H - TOP - BOTTOM);

  function points(key: Key, max: number) {
    return rows
      .map((row) => ({ epoch: row.epoch, value: valueOf(row, key) }))
      .filter((p): p is { epoch: number; value: number } => p.value !== null)
      .map((p) => ({ cx: x(p.epoch), cy: y(p.value, max) }));
  }

  const fmt = (value: number | null) =>
    value === null ? '–' : value.toLocaleString(tag, { maximumSignificantDigits: 4 });
  const showBest = $derived(bestEpoch !== null && rows.some((r) => r.epoch === bestEpoch));
  const allKeys = $derived(panels.flatMap((p) => p.keys));
</script>

{#if rows.length > 0}
  <figure class="history">
    <div class="panels">
      {#each panels as panel (panel.id)}
        {@const max = top(panel)}
        <div class="panel">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            role="img"
            aria-label={`${panel.title}. ${t('run.images.history.alt', { count: rows.length })}`}
            data-panel={panel.id}
          >
            <rect
              class="frame"
              x={LEFT}
              y={TOP}
              width={W - LEFT - RIGHT}
              height={H - TOP - BOTTOM}
            />
            {#each [0, 0.5, 1] as share (share)}
              <text class="tick" x={LEFT - 2} y={y(max * share, max) + 1.5} text-anchor="end">
                {fmt(max * share)}
              </text>
            {/each}
            {#each ticks as epoch (epoch)}
              <text class="tick" x={x(epoch)} y={H - BOTTOM + 8} text-anchor="middle">{epoch}</text>
            {/each}
            {#if showBest}
              <line
                class="best"
                data-testid={`best-${panel.id}`}
                x1={x(bestEpoch as number)}
                x2={x(bestEpoch as number)}
                y1={TOP}
                y2={H - BOTTOM}
              />
            {/if}
            {#each panel.keys as key (key)}
              {@const pts = points(key, max)}
              {#if pts.length > 1}
                <polyline
                  class="line"
                  class:dashed={key.startsWith('val')}
                  data-series={key}
                  style:stroke={`var(--band-${COLOR[key]})`}
                  points={pts.map((p) => `${p.cx},${p.cy}`).join(' ')}
                />
              {/if}
              {#each pts as p, i (i)}
                <circle
                  class="dot"
                  data-series={key}
                  cx={p.cx}
                  cy={p.cy}
                  r="1.6"
                  style:fill={`var(--band-${COLOR[key]})`}
                />
              {/each}
            {/each}
            <text class="axis" x={(LEFT + W - RIGHT) / 2} y={H - 2} text-anchor="middle">
              {t('run.images.history.epoch')}
            </text>
          </svg>
          <h4>{panel.title}</h4>
        </div>
      {/each}
    </div>
    <div>
      <ul class="legend">
        {#each allKeys as key (key)}
          <li>
            <i class:dashed={key.startsWith('val')} style:background={`var(--band-${COLOR[key]})`}
            ></i>
            <span>{t(`run.images.series.${key}`)}</span>
          </li>
        {/each}
        {#if showBest}
          <li class="best-note">
            <i class="best-swatch"></i>
            <span>{t('run.images.bestEpoch', { epoch: bestEpoch ?? 0, total: last })}</span>
          </li>
        {/if}
      </ul>
    </div>
    <details>
      <summary>{t('run.images.history.title')}</summary>
      <div class="scroll">
        <table class="table">
          <caption class="sr">{t('run.images.history.alt', { count: rows.length })}</caption>
          <thead>
            <tr>
              <th scope="col">{t('run.images.history.epoch')}</th>
              {#each allKeys as key (key)}
                <th scope="col" class="num">{t(`run.images.series.${key}`)}</th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each rows as row (row.epoch)}
              <tr>
                <th scope="row">{row.epoch}</th>
                {#each allKeys as key (key)}
                  <td class="num">{fmt(valueOf(row, key))}</td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </details>
  </figure>
{/if}

<style>
  .history {
    margin: 0;
  }

  .panels {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr));
    gap: var(--s-4);
  }

  .panel {
    min-width: 0;
  }

  svg {
    display: block;
    width: 100%;
    height: auto;
  }

  h4 {
    margin: var(--s-1) 0 0;
    font-size: var(--fs-sm);
    text-align: center;
  }

  .frame {
    fill: var(--c-surface);
    stroke: var(--c-line-strong);
    stroke-width: 0.4;
  }

  .line {
    fill: none;
    stroke-width: 1.2;
    stroke-linejoin: round;
  }

  .line.dashed {
    stroke-dasharray: 3 2;
  }

  .best {
    stroke: var(--c-ok);
    stroke-dasharray: 2 2;
    stroke-width: 0.8;
  }

  text {
    fill: var(--c-text-muted);
  }

  .tick {
    font-size: 5px;
  }

  .axis {
    font-size: 5px;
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
  }

  .legend i {
    width: 14px;
    height: 4px;
    flex: none;
  }

  .legend i.dashed {
    background: repeating-linear-gradient(
      90deg,
      currentColor 0 4px,
      transparent 4px 6px
    ) !important;
    color: var(--band-orange);
  }

  .best-swatch {
    border-top: 2px dashed var(--c-ok);
    background: none !important;
    height: 0 !important;
  }

  details {
    margin-top: var(--s-3);
  }

  summary {
    cursor: pointer;
    color: var(--c-text-muted);
    font-size: var(--fs-sm);
  }

  .scroll {
    overflow-x: auto;
  }

  .sr {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
</style>
