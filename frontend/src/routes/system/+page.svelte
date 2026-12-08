<script lang="ts">
  import ApiStatus from '#lib/components/ApiStatus.svelte';
  import { t } from '#lib/i18n/index.svelte.js';
</script>

<h1>{t('nav.system')}</h1>
<div class="body">
  <p class="measure">{t('system.body')}</p>
  <ApiStatus />
</div>

<style>
  .body {
    display: flex;
    flex-direction: column;
    gap: var(--s-4);
    margin-top: var(--s-5);
    color: var(--c-text-muted);
  }
</style>
