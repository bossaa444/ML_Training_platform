<script lang="ts">
  import { onMount } from 'svelte';
  import {
    changePassword,
    createUser,
    listUsers,
    updateUser,
    type GlobalRole,
    type User
  } from '#lib/api/auth.js';
  import Icon from '#lib/components/Icon.svelte';
  import { auth, refreshAuth } from '#lib/auth.svelte.js';
  import { describeError } from '#lib/errors.js';
  import { formatWhen } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';

  const tag = $derived(localeTag());
  // Only an admin sees roles and the controls; the server checks the same rule.
  const isAdmin = $derived(auth.user?.role === 'admin');

  let users = $state<User[]>([]);

  async function loadUsers() {
    users = await listUsers().catch(() => []);
  }

  onMount(() => {
    void loadUsers();
  });

  let newName = $state('');
  let newPassword = $state('');
  let newRole = $state<GlobalRole>('member');
  let added = $state<string | null>(null);
  let addError = $state<string | null>(null);
  let changeError = $state<string | null>(null);

  async function addAccount() {
    addError = null;
    added = null;
    try {
      const made = await (isAdmin
        ? createUser(newName.trim(), newPassword, newRole)
        : createUser(newName.trim(), newPassword));
      added = made.username;
      newName = '';
      newPassword = '';
      await loadUsers();
    } catch (error) {
      addError = describeError(error);
    }
  }

  async function change(person: User, changes: { role?: GlobalRole; disabled?: boolean }) {
    changeError = null;
    try {
      await updateUser(person.id, changes);
    } catch (error) {
      changeError = describeError(error);
    }
    await loadUsers();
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

<section class="block" aria-labelledby="h-accounts">
  <h2 id="h-accounts">{t('system.accounts')}</h2>
  <p class="muted">{t('system.accounts.help')}</p>
  <ul class="people">
    {#each users as person (person.id)}
      <li>
        <strong>{person.username}</strong>
        {#if isAdmin}
          <span class="badge">{t(`role.${person.role ?? 'member'}`)}</span>
          <span class="badge" class:off={person.disabled}>
            {person.disabled ? t('system.accounts.disabled') : t('system.accounts.active')}
          </span>
        {/if}
        <span class="muted">
          {person.last_login_at
            ? t('system.accounts.lastLogin', { when: formatWhen(person.last_login_at, tag) })
            : t('system.accounts.never')}
        </span>
        {#if isAdmin}
          <span class="actions">
            <button
              type="button"
              class="btn"
              onclick={() => change(person, { role: person.role === 'admin' ? 'member' : 'admin' })}
            >
              {person.role === 'admin'
                ? t('system.accounts.makeMember')
                : t('system.accounts.makeAdmin')}
            </button>
            <button
              type="button"
              class="btn"
              onclick={() => change(person, { disabled: !person.disabled })}
            >
              {person.disabled ? t('system.accounts.enable') : t('system.accounts.disable')}
            </button>
          </span>
        {/if}
      </li>
    {/each}
  </ul>
  {#if changeError}
    <p class="problem" role="alert"><Icon name="alert" size={18} />{changeError}</p>
  {/if}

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
      {#if isAdmin}
        <label class="field">
          <span>{t('system.accounts.createWithRole')}</span>
          <select bind:value={newRole}>
            <option value="member">{t('role.member')}</option>
            <option value="admin">{t('role.admin')}</option>
          </select>
        </label>
      {/if}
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

<style>
  .muted {
    color: var(--c-text-muted);
  }

  .block {
    max-width: 44rem;
    margin-top: var(--s-6);
  }

  .block h2 {
    margin-bottom: var(--s-2);
  }

  .people {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    margin: var(--s-3) 0;
    padding: 0;
    list-style: none;
  }

  .people li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-3);
  }

  .actions {
    display: flex;
    gap: var(--s-2);
  }

  .badge {
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .badge.off {
    border-color: var(--c-err);
    color: var(--c-err);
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

  input,
  select {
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
</style>
