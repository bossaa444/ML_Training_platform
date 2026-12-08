<script lang="ts">
  import EmptyState from '#lib/components/EmptyState.svelte';
  import { t } from '#lib/i18n/index.svelte.js';
</script>

<h1>{t('nav.jobs')}</h1>
<div class="body">
  <EmptyState icon="jobs" title={t('jobs.empty.title')} body={t('jobs.empty.body')} />
</div>

<style>
  .body {
    margin-top: var(--s-5);
  }
</style>
