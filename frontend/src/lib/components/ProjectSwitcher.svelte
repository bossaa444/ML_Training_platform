<script lang="ts">
  import { resolve } from '$app/paths';
  import { t } from '#lib/i18n/index.svelte.js';
  import { canManage } from '#lib/permissions.svelte.js';
  import { projects } from '#lib/projects.svelte.js';
  import Icon from './Icon.svelte';
  import ProjectCreate from './ProjectCreate.svelte';

  let creating = $state(false);

  function onChange(event: Event) {
    const id = Number((event.currentTarget as HTMLSelectElement).value);
    if (Number.isInteger(id)) projects.select(id);
  }
</script>

<div class="switcher">
  {#if projects.list.length > 0}
    <label>
      <span class="sr-only">{t('project.switcher.label')}</span>
      <select value={projects.current ?? ''} onchange={onChange} aria-label={t('project.switcher')}>
        {#each projects.list as project (project.id)}
          <option value={project.id}>{project.name} · {t(`role.${project.role}`)}</option>
        {/each}
      </select>
    </label>
  {/if}

  {#if projects.current !== null && canManage()}
    <a
      class="settings"
      href={resolve('/projects/[id]/settings', { id: String(projects.current) })}
      title={t('project.settings')}
      aria-label={t('project.settings')}
    >
      <Icon name="edit" size={16} />
    </a>
  {/if}

  {#if creating}
    <ProjectCreate ondone={() => (creating = false)} oncancel={() => (creating = false)} />
  {:else}
    <button type="button" class="add" onclick={() => (creating = true)}>
      <Icon name="plus" size={16} />
      <span>{t('project.create')}</span>
    </button>
  {/if}
</div>

<style>
  .switcher {
    display: flex;
    align-items: center;
    gap: var(--s-2);
  }

  select,
  .add,
  .settings {
    min-height: 2rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
    cursor: pointer;
  }

  select {
    max-width: 16rem;
  }

  .add,
  .settings {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    text-decoration: none;
  }

  select:hover,
  .add:hover,
  .settings:hover {
    background: var(--c-ground);
  }
</style>
