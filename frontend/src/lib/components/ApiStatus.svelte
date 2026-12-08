<script lang="ts">
  import { onMount } from 'svelte';
  import { fetchHealth, type Health } from '#lib/api/health.js';

  let { fetcher = fetchHealth }: { fetcher?: () => Promise<Health> } = $props();

  let phase = $state<'loading' | 'ready' | 'error'>('loading');
  let version = $state('');

  onMount(async () => {
    try {
      const health = await fetcher();
      version = health.version;
      phase = health.status === 'ok' ? 'ready' : 'error';
    } catch {
      phase = 'error';
    }
  });
</script>

<p role="status" data-phase={phase}>
  {#if phase === 'loading'}
    Checking API…
  {:else if phase === 'ready'}
    API ready (v{version})
  {:else}
    API unavailable
  {/if}
</p>
