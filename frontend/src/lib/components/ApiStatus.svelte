<script lang="ts">
  import { onMount } from 'svelte';
  import { fetchHealth, type Health } from '#lib/api/health.js';
  import { t } from '#lib/i18n/index.svelte.js';
  import Icon from './Icon.svelte';

  let { fetcher = fetchHealth }: { fetcher?: () => Promise<Health> } = $props();

  let phase = $state<'loading' | 'ready' | 'error'>('loading');
  let version = $state('');

  async function check() {
    phase = 'loading';
    try {
      const health = await fetcher();
      version = health.version;
      phase = health.status === 'ok' ? 'ready' : 'error';
    } catch {
      phase = 'error';
    }
  }

  onMount(check);
</script>

<div class="status" data-phase={phase}>
  <p role="status">
    {#if phase === 'ready'}<Icon name="check" size={18} />{/if}
    {#if phase === 'error'}<Icon name="alert" size={18} />{/if}
    <span>
      {#if phase === 'loading'}
        {t('api.checking')}
      {:else if phase === 'ready'}
        {t('api.ready', { version })}
      {:else}
        {t('api.unavailable')}
      {/if}
    </span>
  </p>
  {#if phase === 'error'}
    <button type="button" class="btn" onclick={check}>{t('api.retry')}</button>
  {/if}
</div>

<style>
  .status {
    display: inline-flex;
    align-items: center;
    gap: var(--s-3);
  }

  p {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
  }

  [data-phase='ready'] p {
    color: var(--c-ok);
  }

  [data-phase='error'] p {
    color: var(--c-err);
  }
</style>
