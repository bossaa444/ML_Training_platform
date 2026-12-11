<script lang="ts">
  import { resolve } from '$app/paths';
  import { auth, logOut } from '#lib/auth.svelte.js';
  import { LOCALES, LOCALE_NAMES, i18n, setLocale, t } from '#lib/i18n/index.svelte.js';
  import { isLocale } from '#lib/i18n/translate.js';
  import { jobs } from '#lib/jobs.svelte.js';
  import { setTheme, theme } from '#lib/theme.svelte.js';
  import Icon from './Icon.svelte';
  import ProjectSwitcher from './ProjectSwitcher.svelte';

  function onLocaleChange(event: Event) {
    const value = (event.currentTarget as HTMLSelectElement).value;
    if (isLocale(value)) setLocale(value);
  }

  const nextTheme = $derived(theme.value === 'light' ? 'dark' : 'light');
</script>

<header class="topbar">
  <div class="left">
    <ProjectSwitcher />
  </div>
  <a class="jobs" href={resolve('/jobs')} data-active={jobs.running > 0}>
    <Icon name="jobs" size={18} />
    <span>{jobs.running > 0 ? t('jobs.running', { count: jobs.running }) : t('jobs.idle')}</span>
    {#if jobs.queued > 0}<span class="queued">{t('jobs.queued', { count: jobs.queued })}</span>{/if}
  </a>

  <div class="tools">
    {#if auth.phase === 'in' && auth.user}
      <span class="who" title={t('auth.signedInAs', { name: auth.user.username })}>
        {auth.user.username}
      </span>
      <button type="button" class="theme" onclick={() => logOut()}>
        {t('auth.logout')}
      </button>
    {/if}
    <label class="lang">
      <span class="sr-only">{t('topbar.language')}</span>
      <select value={i18n.locale} onchange={onLocaleChange}>
        {#each LOCALES as code (code)}
          <option value={code}>{LOCALE_NAMES[code]}</option>
        {/each}
      </select>
    </label>

    <button
      type="button"
      class="theme"
      onclick={() => setTheme(nextTheme)}
      aria-label={`${t('topbar.theme')}: ${t(`theme.${nextTheme}`)}`}
      title={`${t('topbar.theme')}: ${t(`theme.${nextTheme}`)}`}
    >
      <Icon name={nextTheme === 'dark' ? 'moon' : 'sun'} size={18} />
      <span>{t(`theme.${nextTheme}`)}</span>
    </button>
  </div>
</header>

<style>
  .topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    height: var(--topbar-h);
    padding: 0 var(--s-4);
    background: var(--c-surface);
    border-bottom: 1px solid var(--c-line);
  }

  .left {
    display: flex;
    flex: 1;
    align-items: center;
    min-width: 0;
  }

  .jobs {
    margin-right: var(--s-4);
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    color: var(--c-text-muted);
    text-decoration: none;
  }

  .queued {
    color: var(--c-text-faint);
  }

  .jobs[data-active='true'] {
    color: var(--c-text);
    font-weight: 600;
  }

  .jobs:hover {
    text-decoration: underline;
  }

  .tools {
    display: flex;
    align-items: center;
    gap: var(--s-3);
  }

  .who {
    max-width: 12rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--c-text-muted);
  }

  select,
  .theme {
    min-height: 2rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
    cursor: pointer;
  }

  .theme {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
  }

  select:hover,
  .theme:hover {
    background: var(--c-ground);
  }
</style>
