<script lang="ts">
  import type { Column } from '#lib/api/datasets.js';
  import { CAST_TYPES, FILL_METHODS, type StepProblem } from '#lib/api/prepare.js';
  import ColumnChecklist from '#lib/components/ColumnChecklist.svelte';
  import FilterBar from '#lib/components/FilterBar.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import { t } from '#lib/i18n/index.svelte.js';
  import { problemText, type UiStep } from '#lib/prepare/steps.svelte.js';

  let {
    step = $bindable(),
    columns,
    problem
  }: { step: UiStep; columns: Column[]; problem: StepProblem | null } = $props();

  const names = $derived(columns.map((c) => c.name));
</script>

<div class="editor">
  {#if step.op === 'drop_columns'}
    <p class="hint">{t('prepare.edit.drop_columns')}</p>
    <ColumnChecklist
      {columns}
      bind:selected={step.columns}
      label={t('prepare.edit.drop_columns')}
    />
  {:else if step.op === 'cast'}
    <label>
      <span>{t('explore.filter.column')}</span>
      <select bind:value={step.column}>
        {#each columns as column (column.name)}
          <option value={column.name}>{column.name} ({column.type})</option>
        {/each}
      </select>
    </label>
    <label>
      <span>{t('prepare.edit.cast_to')}</span>
      <select bind:value={step.to}>
        {#each CAST_TYPES as type (type)}
          <option value={type}>{t(`prepare.type.${type}`)}</option>
        {/each}
      </select>
    </label>
    <p class="hint">{t('prepare.edit.cast_hint')}</p>
  {:else if step.op === 'fill_missing'}
    <label>
      <span>{t('explore.filter.column')}</span>
      <select bind:value={step.column}>
        {#each columns as column (column.name)}
          <option value={column.name}>{column.name} ({column.type})</option>
        {/each}
      </select>
    </label>
    <label>
      <span>{t('prepare.edit.fill_with')}</span>
      <select bind:value={step.method}>
        {#each FILL_METHODS as method (method)}
          <option value={method}>{t(`prepare.method.${method}`)}</option>
        {/each}
      </select>
    </label>
    {#if step.method === 'value'}
      <label>
        <span>{t('explore.filter.value')}</span>
        <input type="text" bind:value={step.value} />
      </label>
    {:else if step.method === 'previous'}
      <p class="hint">{t('prepare.edit.previous_hint')}</p>
    {/if}
  {:else if step.op === 'filter'}
    <p class="hint">{t('prepare.edit.filter')}</p>
    <FilterBar columns={names} bind:filters={step.conditions} />
  {:else if step.op === 'dedupe'}
    <p class="hint">{t('prepare.edit.dedupe')}</p>
    <ColumnChecklist {columns} bind:selected={step.columns} label={t('prepare.edit.dedupe')} />
  {:else if step.op === 'formula'}
    <label>
      <span>{t('prepare.edit.formula_name')}</span>
      <input type="text" bind:value={step.name} />
    </label>
    <label>
      <span>{t('prepare.edit.formula')}</span>
      <input
        type="text"
        class="mono"
        bind:value={step.expression}
        placeholder="[temp] * 1.8 + 32"
        spellcheck="false"
        autocomplete="off"
      />
    </label>
    <details class="help">
      <summary>{t('prepare.edit.formula_help')}</summary>
      <ul>
        <li>{t('prepare.edit.formula_help_columns')}</li>
        <li>{t('prepare.edit.formula_help_operators')}</li>
        <li>{t('prepare.edit.formula_help_functions')}</li>
        <li>{t('prepare.edit.formula_help_text')}</li>
        <li>{t('prepare.edit.formula_help_zero')}</li>
      </ul>
    </details>
  {/if}

  {#if problem}
    <p class="problem" role="alert">
      <Icon name="alert" size={16} />
      <span>{problemText(problem)}</span>
    </p>
  {/if}
</div>

<style>
  .editor {
    display: flex;
    flex-direction: column;
    gap: var(--s-3);
    padding: var(--s-3);
    border-top: 1px solid var(--c-line);
  }

  label {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  select,
  input[type='text'] {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
    font-weight: 400;
  }

  .mono {
    font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace;
  }

  .hint {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .help {
    font-size: var(--fs-xs);
    color: var(--c-text-muted);
  }

  .help ul {
    margin: var(--s-2) 0 0;
    padding-left: var(--s-5);
  }

  .problem {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    color: var(--c-err);
    font-size: var(--fs-xs);
  }
</style>
