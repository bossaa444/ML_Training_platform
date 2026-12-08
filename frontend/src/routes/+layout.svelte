<script lang="ts">
  import '@fontsource-variable/noto-sans';
  import '@fontsource-variable/noto-sans-thai';
  import '@fontsource-variable/noto-sans-sc';
  import '../styles/tokens.css';
  import '../styles/base.css';

  import { onMount } from 'svelte';
  import favicon from '#lib/assets/favicon.svg';
  import Sidebar from '#lib/components/Sidebar.svelte';
  import Topbar from '#lib/components/Topbar.svelte';
  import { initLocale, t } from '#lib/i18n/index.svelte.js';
  import { startSummaryPolling } from '#lib/jobs.svelte.js';
  import { initTheme } from '#lib/theme.svelte.js';
  import type { LayoutProps } from './$types';

  let { children }: LayoutProps = $props();

  let collapsed = $state(false);

  onMount(() => {
    initLocale();
    initTheme();
    return startSummaryPolling();
  });
</script>

<svelte:head>
  <link rel="icon" href={favicon} />
  <title>{t('app.name')}</title>
</svelte:head>

<a class="skip" href="#content">{t('nav.skip')}</a>

<div class="shell">
  <Sidebar {collapsed} ontoggle={() => (collapsed = !collapsed)} />
  <div class="column">
    <Topbar />
    <main id="content" tabindex="-1">
      {@render children()}
    </main>
  </div>
</div>

<style>
  .shell {
    display: flex;
    min-height: 100vh;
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
