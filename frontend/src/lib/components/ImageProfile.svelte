<script lang="ts">
  import type { ImageProfile } from '#lib/api/datasets.js';
  import { formatCount } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { describeWarning } from '#lib/images.js';

  let { profile }: { profile: ImageProfile } = $props();

  const tag = $derived(localeTag());
  const classes = $derived(
    [...profile.classes].sort((a, b) => a.label.localeCompare(b.label, tag, { numeric: true }))
  );
  const biggest = $derived(Math.max(1, ...profile.classes.map((c) => c.count)));
  const formats = $derived(Object.entries(profile.formats).sort((a, b) => b[1] - a[1]));
  const skipped = $derived(
    Object.entries(profile.skipped)
      .filter(([, count]) => count > 0)
      .map(([reason, count]) => describeWarning(`image.skipped.${reason}:${count}`))
  );

  const num = (value: number) =>
    new Intl.NumberFormat(tag, { maximumFractionDigits: 1 }).format(value);
</script>

<div class="overview">
  <section class="classes">
    <h2>{t('images.classes')}</h2>
    {#if profile.labeled}
      <div class="scroll">
        <table class="table" aria-label={t('images.classes')}>
          <thead>
            <tr>
              <th>{t('images.filter.class')}</th>
              <th class="num">{t('images.classes.count')}</th>
              <th class="bar-col"><span class="sr-only">{t('images.classes.count')}</span></th>
            </tr>
          </thead>
          <tbody>
            {#each classes as item (item.label)}
              <tr>
                <td class="label" title={item.label}>{item.label}</td>
                <td class="num">{formatCount(item.count, tag)}</td>
                <td class="bar-col" aria-hidden="true">
                  <span class="bar">
                    <span style:width="{(item.count / biggest) * 100}%"></span>
                  </span>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else}
      <p class="muted">{t('images.unlabeled.help')}</p>
    {/if}
  </section>

  <aside class="facts">
    <p class="total">
      {profile.labeled
        ? t('images.meta', {
            images: formatCount(profile.images, tag),
            classes: formatCount(profile.classes.length, tag)
          })
        : t('images.meta.unlabeled', { images: formatCount(profile.images, tag) })}
    </p>

    <h3>{t('images.size.title')}</h3>
    <table class="table" aria-label={t('images.size.title')}>
      <thead>
        <tr>
          <th></th>
          <th class="num">{t('images.size.min')}</th>
          <th class="num">{t('images.size.max')}</th>
          <th class="num">{t('images.size.mean')}</th>
          <th class="num">{t('images.size.median')}</th>
        </tr>
      </thead>
      <tbody>
        {#each [['width', profile.width], ['height', profile.height]] as const as [name, stats] (name)}
          <tr>
            <th scope="row">{t(`images.size.${name}`)}</th>
            <td class="num">{num(stats.min)}</td>
            <td class="num">{num(stats.max)}</td>
            <td class="num">{num(stats.mean)}</td>
            <td class="num">{num(stats.median)}</td>
          </tr>
        {/each}
      </tbody>
    </table>

    <h3>{t('images.formats')}</h3>
    <ul class="formats">
      {#each formats as [format, count] (format)}
        <li><code>{format}</code> {formatCount(count, tag)}</li>
      {/each}
    </ul>

    <h3>{t('images.skipped')}</h3>
    {#if skipped.length === 0}
      <p class="muted">{t('images.skipped.none')}</p>
    {:else}
      <ul class="skipped">
        {#each skipped as info (info.key)}
          <li>{t(info.key, { count: formatCount(info.count ?? 0, tag) })}</li>
        {/each}
      </ul>
    {/if}
  </aside>
</div>

<style>
  .overview {
    display: grid;
    grid-template-columns: minmax(0, 13fr) minmax(16rem, 7fr);
    gap: var(--s-5);
    align-items: start;
  }

  h2,
  h3 {
    margin-bottom: var(--s-2);
  }

  h3 {
    margin-top: var(--s-4);
    font-size: var(--fs-sm, 0.9rem);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .scroll {
    max-height: 26rem;
    overflow: auto;
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
  }

  .scroll thead th {
    position: sticky;
    top: 0;
    background: var(--c-surface);
  }

  .label {
    max-width: 18rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .bar-col {
    width: 40%;
  }

  .bar {
    display: block;
    height: 0.6rem;
    border-radius: var(--r-1);
    background: var(--c-line);
  }

  .bar span {
    display: block;
    height: 100%;
    border-radius: var(--r-1);
    background: var(--c-action);
  }

  .facts {
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .total {
    font-weight: 600;
  }

  .formats,
  .skipped {
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .formats {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2) var(--s-4);
  }

  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }

  @media (max-width: 1100px) {
    .overview {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
