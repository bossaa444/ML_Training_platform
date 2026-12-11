<script lang="ts">
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import { listUsers, type User } from '#lib/api/auth.js';
  import {
    addMember,
    deleteProject,
    getProject,
    listMembers,
    removeMember,
    renameProject,
    setMemberRole,
    type Member,
    type Project,
    type ProjectRole
  } from '#lib/api/projects.js';
  import { can } from '#lib/access.js';
  import ConfirmDelete from '#lib/components/ConfirmDelete.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import { auth } from '#lib/auth.svelte.js';
  import { describeError } from '#lib/errors.js';
  import { t } from '#lib/i18n/index.svelte.js';
  import { projects } from '#lib/projects.svelte.js';

  const ROLES: ProjectRole[] = ['owner', 'editor', 'viewer'];
  const id = $derived(Number(page.params.id));

  let project = $state<Project | null>(null);
  let members = $state<Member[]>([]);
  let users = $state<User[]>([]);
  let loading = $state(true);
  let failure = $state<string | null>(null);

  // With logins switched off everyone is an admin, as on the server.
  const globalRole = $derived(auth.phase === 'open' ? 'admin' : auth.user?.role);
  const manager = $derived(can(globalRole, project?.role, 'manage'));
  const candidates = $derived(users.filter((u) => !members.some((m) => m.user_id === u.id)));

  async function load() {
    loading = true;
    try {
      project = await getProject(id);
      name = project.name;
      failure = null;
      if (can(globalRole, project.role, 'manage')) {
        members = await listMembers(id);
        users = await listUsers().catch(() => []);
      }
    } catch (error) {
      failure = describeError(error);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    void id;
    void load();
  });

  // ---- rename -----------------------------------------------------------------------------

  let name = $state('');
  let renameError = $state<string | null>(null);
  let saved = $state(false);

  async function rename() {
    renameError = null;
    saved = false;
    try {
      project = await renameProject(id, name.trim());
      name = project.name;
      saved = true;
      await projects.load();
    } catch (error) {
      renameError = describeError(error);
    }
  }

  // ---- delete -----------------------------------------------------------------------------

  let deleteError = $state<string | null>(null);
  let deleting = $state(false);

  async function remove() {
    deleteError = null;
    deleting = true;
    try {
      await deleteProject(id);
      await projects.load();
      await goto(resolve('/'));
    } catch (error) {
      deleteError = describeError(error);
    } finally {
      deleting = false;
    }
  }

  // ---- members ----------------------------------------------------------------------------

  let memberError = $state<string | null>(null);
  let newUser = $state('');
  let newRole = $state<ProjectRole>('editor');

  async function reloadMembers() {
    members = await listMembers(id);
  }

  async function changeRole(member: Member, role: ProjectRole) {
    memberError = null;
    try {
      await setMemberRole(id, member.user_id, role);
    } catch (error) {
      memberError = describeError(error);
    }
    await reloadMembers().catch(() => {});
  }

  async function removeFromProject(member: Member) {
    memberError = null;
    try {
      await removeMember(id, member.user_id);
    } catch (error) {
      memberError = describeError(error);
    }
    await reloadMembers().catch(() => {});
  }

  async function add() {
    memberError = null;
    try {
      await addMember(id, Number(newUser), newRole);
      newUser = '';
    } catch (error) {
      memberError = describeError(error);
    }
    await reloadMembers().catch(() => {});
  }
</script>

<h1>{t('projectSettings.title')}</h1>

{#if failure}
  <p class="problem" role="alert"><Icon name="alert" size={18} />{failure}</p>
{:else if project && !loading}
  <p class="muted">{project.name}</p>

  {#if !manager}
    <p class="notice" role="status">{t('projectSettings.readonly')}</p>
  {:else}
    <section class="block" aria-labelledby="h-rename">
      <h2 id="h-rename">{t('projectSettings.rename')}</h2>
      <form
        class="row"
        onsubmit={(event) => {
          event.preventDefault();
          void rename();
        }}
      >
        <label class="field">
          <span>{t('projectSettings.rename')}</span>
          <input type="text" bind:value={name} maxlength="100" required />
        </label>
        <button type="submit" class="btn btn-primary" disabled={!name.trim()}>
          {t('projectSettings.save')}
        </button>
      </form>
      {#if saved}
        <p class="ok" role="status"><Icon name="check" size={16} />{t('projectSettings.saved')}</p>
      {/if}
      {#if renameError}
        <p class="problem" role="alert"><Icon name="alert" size={18} />{renameError}</p>
      {/if}
    </section>

    <section class="block" aria-labelledby="h-members">
      <h2 id="h-members">{t('projectSettings.members')}</h2>
      <table class="table">
        <thead>
          <tr>
            <th>{t('projectSettings.members.user')}</th>
            <th>{t('projectSettings.members.role')}</th>
            <th>{t('projectSettings.members.status')}</th>
            <th>{t('projectSettings.members.actions')}</th>
          </tr>
        </thead>
        <tbody>
          {#each members as member (member.user_id)}
            <tr>
              <td>{member.username}</td>
              <td>
                <select
                  aria-label={`${t('projectSettings.members.changeRole')}: ${member.username}`}
                  value={member.role}
                  onchange={(event) => changeRole(member, event.currentTarget.value as ProjectRole)}
                >
                  {#each ROLES as role (role)}
                    <option value={role}>{t(`role.${role}`)}</option>
                  {/each}
                </select>
              </td>
              <td>
                {#if member.disabled}
                  <span class="badge">{t('system.accounts.disabled')}</span>
                {/if}
              </td>
              <td>
                <ConfirmDelete
                  label={t('projectSettings.members.remove')}
                  warning={t('projectSettings.members.removeConfirm', { name: member.username })}
                  onconfirm={() => removeFromProject(member)}
                />
              </td>
            </tr>
          {/each}
        </tbody>
      </table>

      <form
        class="form"
        onsubmit={(event) => {
          event.preventDefault();
          void add();
        }}
      >
        <h3>{t('projectSettings.members.add')}</h3>
        <div class="row">
          <label class="field">
            <span>{t('projectSettings.members.user')}</span>
            <select bind:value={newUser} required>
              <option value="" disabled>{t('projectSettings.members.choose')}</option>
              {#each candidates as person (person.id)}
                <option value={String(person.id)}>{person.username}</option>
              {/each}
            </select>
          </label>
          <label class="field">
            <span>{t('projectSettings.members.role')}</span>
            <select bind:value={newRole}>
              {#each ROLES as role (role)}
                <option value={role}>{t(`role.${role}`)}</option>
              {/each}
            </select>
          </label>
          <button type="submit" class="btn" disabled={!newUser}>
            <Icon name="plus" size={16} />
            {t('projectSettings.members.add')}
          </button>
        </div>
      </form>
      {#if memberError}
        <p class="problem" role="alert"><Icon name="alert" size={18} />{memberError}</p>
      {/if}
    </section>

    <section class="block" aria-labelledby="h-delete">
      <h2 id="h-delete">{t('projectSettings.delete')}</h2>
      <ConfirmDelete
        label={t('projectSettings.delete')}
        warning={t('projectSettings.delete.confirm', { name: project.name })}
        busy={deleting}
        onconfirm={remove}
      />
      {#if deleteError}
        <p class="problem" role="alert"><Icon name="alert" size={18} />{deleteError}</p>
      {/if}
    </section>
  {/if}
{/if}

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

  .badge {
    padding: 0 var(--s-2);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .notice,
  .problem,
  .ok {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    margin-top: var(--s-3);
  }

  .notice {
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface);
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
