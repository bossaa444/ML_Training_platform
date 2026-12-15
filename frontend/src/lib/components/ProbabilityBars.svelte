<script lang="ts">
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  let { items }: { items: { label: string; probability: number }[] } = $props();

  const sorted = $derived([...items].sort((a, b) => b.probability - a.probability));
  const text = (value: number) =>
    value.toLocaleString(localeTag(), {
      style: 'percent',
      minimumFractionDigits: 1,
      maximumFractionDigits: 1
    });
</script>

<table class="bars">
  <caption class="sr-only">{t('images.predict.top')}</caption>
  <thead class="sr-only">
    <tr>
      <th scope="col">{t('images.predict.class')}</th>
      <th scope="col">{t('images.predict.probability')}</th>
    </tr>
  </thead>
  <tbody>
    {#each sorted as item, index (item.label)}
      <tr class:first={index === 0}>
        <th scope="row" class="name" title={item.label}>{item.label}</th>
        <td class="track">
          <span class="bar" aria-hidden="true">
            <i style:width={`${Math.max(0, Math.min(1, item.probability)) * 100}%`}></i>
          </span>
        </td>
        <td class="value">{text(item.probability)}</td>
      </tr>
    {/each}
  </tbody>
</table>

<style>
  .bars {
    width: 100%;
    border-collapse: separate;
    border-spacing: 0 var(--s-2);
  }

  .name {
    max-width: 12rem;
    overflow: hidden;
    padding-right: var(--s-3);
    font-weight: normal;
    text-align: left;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .track {
    width: 100%;
  }

  .bar {
    display: block;
    height: 10px;
    border-radius: var(--r-1);
    background: var(--c-line);
    overflow: hidden;
  }

  .bar i {
    display: block;
    height: 100%;
    background: var(--c-line-strong);
  }

  .value {
    padding-left: var(--s-3);
    font-variant-numeric: tabular-nums;
    text-align: right;
    white-space: nowrap;
  }

  .first .name,
  .first .value {
    font-size: var(--fs-lg, 1.125rem);
    font-weight: 700;
  }

  .first .bar {
    height: 14px;
  }

  .first .bar i {
    background: var(--c-info);
  }
</style>
