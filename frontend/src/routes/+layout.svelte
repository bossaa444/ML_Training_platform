<script lang="ts">
  import '@fontsource-variable/noto-sans';
  import '@fontsource-variable/noto-sans-thai';
  import '@fontsource-variable/noto-sans-sc';
  import '../styles/tokens.css';
  import '../styles/base.css';

  import { onMount } from 'svelte';
  import favicon from '#lib/assets/favicon.svg';
  import LoginForm from '#lib/components/LoginForm.svelte';
  import Sidebar from '#lib/components/Sidebar.svelte';
  import Topbar from '#lib/components/Topbar.svelte';
  import { auth, refreshAuth, watchLogin } from '#lib/auth.svelte.js';
  import { initLocale, t } from '#lib/i18n/index.svelte.js';
  import { startSummaryPolling } from '#lib/jobs.svelte.js';
  import { initTheme } from '#lib/theme.svelte.js';
  import type { LayoutProps } from './$types';

  let { children }: LayoutProps = $props();

  let collapsed = $state(false);

  onMount(() => {
    initLocale();
    initTheme();
    const stopWatching = watchLogin();
    void refreshAuth();
    return stopWatching;
  });

  // job counts are polled only while someone is logged in (or logins are off)
  const ready = $derived(auth.phase === 'in' || auth.phase === 'open');
  $effect(() => {
    if (ready) return startSummaryPolling();
  });
</script>

<svelte:head>
  <link rel="icon" href={favicon} />
  <title>{t('app.name')}</title>
</svelte:head>

<a class="skip" href="#content">{t('nav.skip')}</a>

{#if ready}
  <div class="shell">
    <Sidebar {collapsed} ontoggle={() => (collapsed = !collapsed)} />
    <div class="column">
      <Topbar />
      <main id="content" tabindex="-1">
        {@render children()}
      </main>
    </div>
  </div>
{:else if auth.phase === 'login' || auth.phase === 'setup'}
  <LoginForm mode={auth.phase} />
{:else if auth.phase === 'error'}
  <div class="wait">
    <p role="alert">{t('auth.loadError')}</p>
    <button type="button" class="btn" onclick={() => refreshAuth()}>{t('api.retry')}</button>
  </div>
{:else}
  <div class="wait"><p role="status">{t('auth.checking')}</p></div>
{/if}

<style>
  .shell {
    display: flex;
    min-height: 100vh;
  }

  .wait {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--s-3);
    padding: var(--s-6);
    color: var(--c-text-muted);
  }

  .column {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
  }

  main {
    flex: 1;
    min-width: 0;
    padding: var(--s-5);
    outline: none;
  }

  .skip {
    position: absolute;
    left: var(--s-3);
    top: -4rem;
    z-index: 10;
    padding: var(--s-2) var(--s-4);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    box-shadow: var(--shadow-pop);
  }

  .skip:focus {
    top: var(--s-3);
  }

  @media (max-width: 1100px) {
    main {
      padding: var(--s-4);
    }
  }
</style>
