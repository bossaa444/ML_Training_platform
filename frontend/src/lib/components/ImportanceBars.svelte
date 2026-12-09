<script lang="ts">
  import { percentText } from '#lib/explore/columns.js';
  import { localeTag } from '#lib/i18n/index.svelte.js';

  let { items }: { items: { feature: string; importance: number }[] } = $props();

  const peak = $derived(Math.max(1e-12, ...items.map((i) => i.importance)));
</script>

<ul class="bars">
  {#each items as item (item.feature)}
    <li>
      <span class="name" title={item.feature}>{item.feature}</span>
      <span class="bar" aria-hidden="true">
        <i style:width={`${(item.importance / peak) * 100}%`}></i>
      </span>
      <span class="value">{percentText(item.importance, localeTag())}</span>
    </li>
  {/each}
</ul>

<style>
  .bars {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  li {
    display: grid;
    grid-template-columns: minmax(6rem, 12rem) minmax(4rem, 1fr) 3.5rem;
    align-items: center;
    gap: var(--s-3);
  }

  .name {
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

  .value {
    text-align: right;
  }
</style>
