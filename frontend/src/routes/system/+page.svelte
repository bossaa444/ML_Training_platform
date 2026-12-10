<script lang="ts">
  import { onMount } from 'svelte';
  import {
    changePassword,
    createUser,
    getStats,
    listUsers,
    type Stats,
    type User
  } from '#lib/api/auth.js';
  import ApiStatus from '#lib/components/ApiStatus.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import ProgressBar from '#lib/components/ProgressBar.svelte';
  import { auth, refreshAuth } from '#lib/auth.svelte.js';
  import { describeError } from '#lib/errors.js';
  import { formatBytes, formatCount, formatWhen } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  const POLL_MS = 5000;
  const KEPT = ['datasets', 'uploads', 'runs', 'predictions', 'tmp'] as const;
  const STATES = ['queued', 'running', 'succeeded', 'failed', 'cancelled'] as const;
  const tag = $derived(localeTag());

  let stats = $state<Stats | null>(null);
  let failed = $state(false);
  let users = $state<User[]>([]);

  async function loadStats() {
    try {
      stats = await getStats();
      failed = false;
    } catch {
      failed = stats === null;
    }
  }

  async function loadUsers() {
    if (auth.phase !== 'in') return;
    users = await listUsers().catch(() => []);
  }

  onMount(() => {
    void loadStats();
    void loadUsers();
    const poll = setInterval(() => {
      if (!document.hidden) void loadStats();
    }, POLL_MS);
    return () => clearInterval(poll);
  });

  const bytes = (value: number) => formatBytes(value, tag);
  const whole = (value: number) => Math.round(value);

  // ---- accounts ---------------------------------------------------------------------------

  let newName = $state('');
  let newPassword = $state('');
  let added = $state<string | null>(null);
  let addError = $state<string | null>(null);

  async function addAccount() {
    addError = null;
    added = null;
    try {
      const made = await createUser(newName.trim(), newPassword);
      added = made.username;
      newName = '';
      newPassword = '';
      await loadUsers();
    } catch (error) {
      addError = describeError(error);
    }
  }

  let current = $state('');
  let next = $state('');
  let passwordError = $state<string | null>(null);

  async function changeOwnPassword() {
    passwordError = null;
    try {
      await changePassword(current, next);
      current = '';
      next = '';
      await refreshAuth(); // every login of this account has ended, so this shows the login form
    } catch (error) {
      passwordError = describeError(error);
    }
  }
</script>

<h1>{t('nav.system')}</h1>
{#if stats}
  <p class="muted">{t('system.version', { version: stats.version })}</p>
{/if}

{#if failed}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {t('system.loadError')}
    <button type="button" class="btn" onclick={() => loadStats()}>{t('api.retry')}</button>
  </p>
{/if}

{#if stats}
  <div class="cards">
    <section class="card" aria-labelledby="h-cpu">
      <h2 id="h-cpu">{t('system.cpu')}</h2>
      <p class="big">{whole(stats.cpu.percent)}%</p>
      <ProgressBar value={whole(stats.cpu.percent)} label={t('system.cpu')} />
      <p class="muted">{t('system.cpu.cores', { count: stats.cpu.cores })}</p>
    </section>

    <section class="card" aria-labelledby="h-mem">
      <h2 id="h-mem">{t('system.memory')}</h2>
      <p class="big">{whole(stats.memory.percent)}%</p>
      <ProgressBar value={whole(stats.memory.percent)} label={t('system.memory')} />
      <p class="muted">
        {t('system.memory.used', {
          used: bytes(stats.memory.used_bytes),
          total: bytes(stats.memory.total_bytes)
        })}
      </p>
    </section>

    <section class="card" aria-labelledby="h-disk">
      <h2 id="h-disk">{t('system.disk')}</h2>
      <p class="big">{whole((stats.disk.used_bytes / stats.disk.total_bytes) * 100)}%</p>
      <ProgressBar
        value={whole((stats.disk.used_bytes / stats.disk.total_bytes) * 100)}
        label={t('system.disk')}
      />
      <p class="muted">
        {t('system.disk.free', {
          free: bytes(stats.disk.free_bytes),
          total: bytes(stats.disk.total_bytes)
        })}
      </p>
    </section>

    <section class="card" aria-labelledby="h-gpu">
      <h2 id="h-gpu">{t('system.gpu')}</h2>
      {#if stats.gpus.length === 0}
        <p class="muted">{t('system.gpu.none')}</p>
      {:else}
        {#each stats.gpus as gpu, i (i)}
          <p class="big small">{gpu.name}</p>
          {#if gpu.memory_used_mb !== null && gpu.utilization_percent !== null}
            <ProgressBar
              value={whole((gpu.memory_used_mb / gpu.memory_mb) * 100)}
              label={gpu.name}
            />
            <p class="muted">
              {t('system.gpu.use', {
                used: bytes(gpu.memory_used_mb * 1024 ** 2),
                total: bytes(gpu.memory_mb * 1024 ** 2),
                load: gpu.utilization_percent
              })}
            </p>
          {/if}
        {/each}
      {/if}
    </section>
  </div>

  <section class="block" aria-labelledby="h-queue">
    <h2 id="h-queue">{t('system.queue')}</h2>
    <ul class="inline">
      {#each STATES as state (state)}
        <li>
          <span class="count">{formatCount(stats.queue[state] ?? 0, tag)}</span>
          <span class="muted">{t(`jobs.status.${state}`)}</span>
        </li>
      {/each}
    </ul>
  </section>

  <section class="block" aria-labelledby="h-kept">
    <h2 id="h-kept">{t('system.kept')}</h2>
    <table class="table">
      <tbody>
        {#each KEPT as name (name)}
          <tr>
            <td>{t(`system.kept.${name}`)}</td>
            <td class="num">{bytes(stats.disk.kept_bytes[name] ?? 0)}</td>
          </tr>
        {/each}
        <tr>
          <td>{t('system.kept.database')}</td>
          <td class="num">{bytes(stats.disk.database_bytes)}</td>
        </tr>
      </tbody>
    </table>
  </section>
{/if}

{#if auth.phase === 'in'}
  <section class="block" aria-labelledby="h-accounts">
    <h2 id="h-accounts">{t('system.accounts')}</h2>
    <p class="muted">{t('system.accounts.help')}</p>
    <ul class="people">
      {#each users as person (person.id)}
        <li>
          <strong>{person.username}</strong>
          <span class="muted">
            {person.last_login_at
              ? t('system.accounts.lastLogin', { when: formatWhen(person.last_login_at, tag) })
              : t('system.accounts.never')}
          </span>
        </li>
      {/each}
    </ul>

    <form
      class="form"
      onsubmit={(event) => {
        event.preventDefault();
        void addAccount();
      }}
    >
      <h3>{t('system.accounts.add')}</h3>
      <div class="row">
        <label class="field">
          <span>{t('auth.username')}</span>
          <input type="text" bind:value={newName} autocomplete="off" maxlength="64" required />
        </label>
        <label class="field">
          <span>{t('auth.password')}</span>
          <input type="password" bind:value={newPassword} autocomplete="new-password" required />
        </label>
        <button type="submit" class="btn" disabled={!newName || !newPassword}>
          <Icon name="plus" size={16} />
          {t('system.accounts.add')}
        </button>
      </div>
      {#if added}
        <p class="ok" role="status">
          <Icon name="check" size={16} />
          {t('system.accounts.added', { name: added })}
        </p>
      {/if}
      {#if addError}
        <p class="problem" role="alert"><Icon name="alert" size={18} />{addError}</p>
      {/if}
    </form>

    <form
      class="form"
      onsubmit={(event) => {
        event.preventDefault();
        void changeOwnPassword();
      }}
    >
      <h3>{t('system.password')}</h3>
      <div class="row">
        <label class="field">
          <span>{t('system.password.current')}</span>
          <input type="password" bind:value={current} autocomplete="current-password" required />
        </label>
        <label class="field">
          <span>{t('system.password.new')}</span>
          <input type="password" bind:value={next} autocomplete="new-password" required />
        </label>
        <button type="submit" class="btn" disabled={!current || !next}>
          {t('system.password.change')}
        </button>
      </div>
      {#if passwordError}
        <p class="problem" role="alert"><Icon name="alert" size={18} />{passwordError}</p>
      {/if}
    </form>
  </section>
{/if}

<div class="foot"><ApiStatus /></div>

<style>
  .muted {
    color: var(--c-text-muted);
  }

  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
    gap: var(--s-4);
    margin-top: var(--s-5);
  }

  .card {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .big {
    font-size: var(--fs-xl, 1.5rem);
    font-variant-numeric: tabular-nums;
    font-weight: 600;
  }

  .big.small {
    font-size: var(--fs-md, 1rem);
  }

  .block {
    max-width: 44rem;
    margin-top: var(--s-6);
  }

  .block h2 {
    margin-bottom: var(--s-2);
  }

  .inline {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-5);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .count {
    display: block;
    font-size: var(--fs-lg);
    font-variant-numeric: tabular-nums;
    font-weight: 600;
  }

  .people {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    margin: var(--s-3) 0;
    padding: 0;
    list-style: none;
  }

  .people li {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-3);
  }

  .form {
    margin-top: var(--s-4);
  }

  .form h3 {
    margin-bottom: var(--s-2);
    font-size: var(--fs-sm);
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: var(--s-3);
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
  }

  .field span {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  input {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .problem,
  .ok {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    margin-top: var(--s-2);
  }

  .problem {
    flex-wrap: wrap;
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .ok {
    color: var(--c-ok);
  }

  .foot {
    margin-top: var(--s-6);
    color: var(--c-text-muted);
  }
</style>
