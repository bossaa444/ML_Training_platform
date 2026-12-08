<script lang="ts">
  import EmptyState from '#lib/components/EmptyState.svelte';
  import { t } from '#lib/i18n/index.svelte.js';
</script>

<h1>{t('nav.connectors')}</h1>
<div class="body">
  <EmptyState
    icon="connectors"
    title={t('connectors.empty.title')}
    body={t('connectors.empty.body')}
  />
</div>

<style>
  .body {
    margin-top: var(--s-5);
  }
</style>
