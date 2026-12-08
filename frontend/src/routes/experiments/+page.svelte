<script lang="ts">
  import EmptyState from '#lib/components/EmptyState.svelte';
  import { t } from '#lib/i18n/index.svelte.js';
</script>

<h1>{t('nav.experiments')}</h1>
<div class="body">
  <EmptyState
    icon="experiments"
    title={t('experiments.empty.title')}
    body={t('experiments.empty.body')}
  />
</div>

<style>
  .body {
    margin-top: var(--s-5);
  }
</style>
