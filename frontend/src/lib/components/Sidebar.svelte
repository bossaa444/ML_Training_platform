<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { t } from '#lib/i18n/index.svelte.js';
  import Icon, { type IconName } from './Icon.svelte';

  let { collapsed, ontoggle }: { collapsed: boolean; ontoggle: () => void } = $props();

  const items: {
    href: '/datasets' | '/experiments' | '/connectors' | '/jobs' | '/system';
    key: string;
    icon: IconName;
  }[] = [
    { href: '/datasets', key: 'nav.datasets', icon: 'datasets' },
    { href: '/experiments', key: 'nav.experiments', icon: 'experiments' },
    { href: '/connectors', key: 'nav.connectors', icon: 'connectors' },
    { href: '/jobs', key: 'nav.jobs', icon: 'jobs' },
    { href: '/system', key: 'nav.system', icon: 'system' }
  ];

  const isActive = (href: string) =>
    page.url.pathname === href || page.url.pathname.startsWith(`${href}/`);
</script>

<aside class="rail" class:collapsed>
  <div class="brand">
    {#if !collapsed}<span class="brand-name">{t('app.name')}</span>{/if}
  </div>

  <nav aria-label={t('nav.main')}>
    <ul>
      {#each items as item (item.href)}
        <li>
          <a
            href={resolve(item.href)}
            class:active={isActive(item.href)}
            aria-current={isActive(item.href) ? 'page' : undefined}
            title={collapsed ? t(item.key) : undefined}
          >
            <Icon name={item.icon} />
            <span class="label" class:sr-only={collapsed}>{t(item.key)}</span>
          </a>
        </li>
      {/each}
    </ul>
  </nav>

  <button
    type="button"
    class="toggle"
    onclick={ontoggle}
    aria-label={collapsed ? t('nav.expand') : t('nav.collapse')}
    title={collapsed ? t('nav.expand') : t('nav.collapse')}
  >
    <Icon name={collapsed ? 'chevron-right' : 'chevron-left'} />
  </button>
</aside>

<style>
  .rail {
    display: flex;
    flex-direction: column;
    width: var(--rail-w);
    background: var(--c-rail);
    color: var(--c-rail-text);
    transition: width var(--dur) var(--ease-out);
    overflow: hidden;
  }

  .rail.collapsed {
    width: var(--rail-w-collapsed);
  }

  .brand {
    display: flex;
    align-items: center;
    height: var(--topbar-h);
    padding: 0 var(--s-4);
    border-bottom: 1px solid var(--c-rail-line);
  }

  .brand-name {
    color: var(--c-rail-text-strong);
    font-weight: 600;
    white-space: nowrap;
  }

  nav {
    flex: 1;
    padding: var(--s-3) var(--s-2);
  }

  ul {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  a {
    display: flex;
    align-items: center;
    gap: var(--s-3);
    min-height: 2.5rem;
    padding: 0 var(--s-3);
    border-radius: var(--r-2);
    color: inherit;
    text-decoration: none;
    white-space: nowrap;
    transition: background-color 120ms ease-out;
  }

  a:hover {
    background: var(--c-rail-hover);
    color: var(--c-rail-text-strong);
  }

  a.active {
    background: var(--c-rail-active);
    color: var(--c-rail-text-strong);
    font-weight: 600;
  }

  a:focus-visible,
  .toggle:focus-visible {
    outline-color: var(--c-rail-focus);
  }

  .toggle {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 2.5rem;
    margin: var(--s-2);
    border: 0;
    border-radius: var(--r-2);
    background: transparent;
    color: var(--c-rail-text);
    cursor: pointer;
  }

  .toggle:hover {
    background: var(--c-rail-hover);
    color: var(--c-rail-text-strong);
  }
</style>
