<script lang="ts">
  import ApiStatus from '#lib/components/ApiStatus.svelte';
  import EmptyState from '#lib/components/EmptyState.svelte';
  import { t } from '#lib/i18n/index.svelte.js';
  import Icon from '#lib/components/Icon.svelte';
</script>

<div class="head">
  <h1>{t('nav.datasets')}</h1>
  <button type="button" class="btn btn-primary" disabled title={t('common.notAvailable')}>
    <Icon name="upload" size={18} />
    {t('datasets.upload')}
  </button>
</div>

<div class="grid">
  <section aria-labelledby="ds-title">
    <h2 id="ds-title" class="sr-only">{t('nav.datasets')}</h2>
    <EmptyState icon="datasets" title={t('datasets.empty.title')} body={t('datasets.empty.body')} />
  </section>

  <section aria-labelledby="run-title" class="running">
    <h2 id="run-title">{t('jobs.runningNow')}</h2>
    <p class="muted">{t('jobs.idle')}</p>
  </section>
</div>

<footer>
  <ApiStatus />
</footer>

<style>
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-4);
    margin-bottom: var(--s-5);
  }

  .grid {
    display: grid;
    grid-template-columns: minmax(0, 13fr) minmax(16rem, 7fr);
    gap: var(--s-5);
    align-items: start;
  }

  .running {
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .running h2 {
    margin-bottom: var(--s-2);
  }

  .muted {
    color: var(--c-text-muted);
  }

  footer {
    margin-top: var(--s-6);
  }
</style>
