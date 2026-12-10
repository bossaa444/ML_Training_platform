<script lang="ts">
  import Icon from '#lib/components/Icon.svelte';
  import { createFirstAccount, logIn } from '#lib/auth.svelte.js';
  import { describeError } from '#lib/errors.js';
  import { LOCALES, LOCALE_NAMES, i18n, setLocale, t } from '#lib/i18n/index.svelte.js';
  import { isLocale } from '#lib/i18n/translate.js';

  let { mode }: { mode: 'login' | 'setup' } = $props();

  const MIN_PASSWORD = 8;
  let username = $state('');
  let password = $state('');
  let busy = $state(false);
  let failure = $state<string | null>(null);

  async function submit() {
    busy = true;
    failure = null;
    try {
      if (mode === 'setup') await createFirstAccount(username.trim(), password);
      else await logIn(username.trim(), password);
    } catch (error) {
      failure = describeError(error);
      password = '';
    } finally {
      busy = false;
    }
  }

  function onLocaleChange(event: Event) {
    const value = (event.currentTarget as HTMLSelectElement).value;
    if (isLocale(value)) setLocale(value);
  }
</script>

<div class="page">
  <form
    class="card"
    aria-labelledby="h-auth"
    onsubmit={(event) => {
      event.preventDefault();
      void submit();
    }}
  >
    <p class="brand">{t('app.name')}</p>
    <h1 id="h-auth">{mode === 'setup' ? t('auth.title.setup') : t('auth.title.login')}</h1>
    {#if mode === 'setup'}
      <p class="muted">{t('auth.setup.help')}</p>
    {/if}

    <label class="field">
      <span>{t('auth.username')}</span>
      <input type="text" bind:value={username} autocomplete="username" maxlength="64" required />
    </label>
    <label class="field">
      <span>{t('auth.password')}</span>
      <input
        type="password"
        bind:value={password}
        autocomplete={mode === 'setup' ? 'new-password' : 'current-password'}
        required
      />
      {#if mode === 'setup'}
        <span class="hint">{t('auth.password.help', { min: MIN_PASSWORD })}</span>
      {/if}
    </label>

    {#if failure}
      <p class="problem" role="alert">
        <Icon name="alert" size={18} />
        {failure}
      </p>
    {/if}

    <button type="submit" class="btn btn-primary" disabled={busy || !username || !password}>
      {#if mode === 'setup'}
        {t('auth.setup.submit')}
      {:else}
        {busy ? t('auth.logging') : t('auth.login')}
      {/if}
    </button>

    <label class="lang">
      <span class="sr-only">{t('topbar.language')}</span>
      <select value={i18n.locale} onchange={onLocaleChange}>
        {#each LOCALES as code (code)}
          <option value={code}>{LOCALE_NAMES[code]}</option>
        {/each}
      </select>
    </label>
  </form>
</div>

<style>
  .page {
    display: grid;
    place-items: center;
    min-height: 100vh;
    padding: var(--s-4);
    background: var(--c-ground);
  }

  .card {
    display: flex;
    flex-direction: column;
    gap: var(--s-4);
    width: min(100%, 24rem);
    padding: var(--s-5);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .brand {
    color: var(--c-text-muted);
    font-size: var(--fs-sm);
    font-weight: 600;
  }

  .muted {
    color: var(--c-text-muted);
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
  }

  .field > span:first-child {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  .hint {
    color: var(--c-text-faint);
    font-size: var(--fs-xs);
  }

  input,
  select {
    min-height: 2.5rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .problem {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    padding: var(--s-3);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .lang select {
    min-height: 2rem;
    width: max-content;
  }
</style>
