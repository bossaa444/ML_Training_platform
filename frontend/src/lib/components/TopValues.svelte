<script lang="ts">
  import type { TopValue } from '#lib/api/datasets.js';
  import { percentText } from '#lib/explore/columns.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag } from '#lib/i18n/index.svelte.js';

  let {
    top,
    total,
    limit = top.length
  }: { top: TopValue[]; total: number; limit?: number } = $props();

  const shown = $derived(top.slice(0, limit));
  const peak = $derived(Math.max(1, ...shown.map((v) => v.count)));
</script>

<ul class="top">
  {#each shown as item (item.value)}
    <li>
      <span class="value" title={item.value}>{item.value}</span>
      <span class="bar" aria-hidden="true">
        <i style:width={`${(item.count / peak) * 100}%`}></i>
      </span>
      <span class="count">
        {formatCount(item.count, localeTag())}
        <span class="share">{percentText(total ? item.count / total : 0, localeTag())}</span>
      </span>
    </li>
  {/each}
</ul>

<style>
  .top {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  li {
    display: grid;
    grid-template-columns: minmax(4rem, 1fr) minmax(3rem, 1.2fr) auto;
    align-items: center;
    gap: var(--s-2);
  }

  .value {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .bar {
    height: 10px;
    background: var(--c-line);
    border-radius: var(--r-1);
    overflow: hidden;
  }

  .bar i {
    display: block;
    height: 100%;
    background: var(--c-info);
  }

  .count {
    min-width: 6.5rem;
    text-align: right;
    white-space: nowrap;
  }

  .share {
    margin-left: var(--s-2);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }
</style>
