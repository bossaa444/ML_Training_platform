<script lang="ts">
  import Icon from '#lib/components/Icon.svelte';
  import { describeError } from '#lib/errors.js';
  import { t } from '#lib/i18n/index.svelte.js';
  import { projects } from '#lib/projects.svelte.js';

  let { ondone, oncancel }: { ondone?: () => void; oncancel?: () => void } = $props();

  let name = $state('');
  let busy = $state(false);
  let problem = $state<string | null>(null);

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed || busy) return;
    busy = true;
    problem = null;
    try {
      await projects.create(trimmed);
      name = '';
      ondone?.();
    } catch (error) {
      problem = describeError(error);
    } finally {
      busy = false;
    }
  }
</script>

<form class="create" onsubmit={submit}>
  <label>
    <span>{t('project.create.name')}</span>
    <input type="text" bind:value={name} maxlength="120" required />
  </label>
  <button type="submit" class="btn btn-primary" disabled={busy || name.trim() === ''}>
    {t('project.create.submit')}
  </button>
  {#if oncancel}
    <button type="button" class="btn" onclick={oncancel}>{t('jobs.cancel')}</button>
  {/if}
  {#if problem}
    <p class="problem" role="alert">
      <Icon name="alert" size={16} />
      {problem}
    </p>
  {/if}
</form>

<style>
  .create {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: var(--s-2);
  }

  label {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    color: var(--c-text-muted);
  }

  input {
    min-height: 2rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .problem {
    display: flex;
    flex-basis: 100%;
    align-items: center;
    gap: var(--s-2);
    color: var(--c-err);
  }
</style>
