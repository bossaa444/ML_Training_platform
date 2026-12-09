<script lang="ts">
  import type { ParamSpec } from '#lib/api/training.js';
  import { parseIntList } from '#lib/training/models.js';

  let { spec, value = $bindable() }: { spec: ParamSpec; value: unknown } = $props();

  // a list is typed as text ("128, 64"); the last good list is kept while the text is mid-edit
  let listText = $state(Array.isArray(value) ? value.join(', ') : '');
  let listBad = $state(false);

  function editList(text: string) {
    listText = text;
    const parsed = parseIntList(text);
    listBad = parsed === null;
    if (parsed) value = parsed;
  }

  $effect(() => {
    // the value was reset from outside (back to the defaults)
    if (spec.kind === 'int_list' && Array.isArray(value) && !listBad) listText = value.join(', ');
  });

  const hint = $derived(spec.min !== null && spec.max !== null ? `${spec.min} – ${spec.max}` : '');
</script>

<label class="field">
  <span class="name">{spec.name}</span>
  {#if spec.kind === 'choice'}
    <select bind:value>
      {#each spec.choices as choice (choice)}
        <option value={choice}>{choice}</option>
      {/each}
    </select>
  {:else if spec.kind === 'int_list'}
    <input
      type="text"
      inputmode="numeric"
      value={listText}
      aria-invalid={listBad}
      oninput={(event) => editList(event.currentTarget.value)}
    />
  {:else}
    <input
      type="number"
      min={spec.min ?? undefined}
      max={spec.max ?? undefined}
      step={spec.kind === 'int' ? 1 : 'any'}
      bind:value
    />
  {/if}
  {#if hint}<span class="hint">{hint}</span>{/if}
</label>

<style>
  .field {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    min-width: 0;
  }

  .name {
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

  input[aria-invalid='true'] {
    border-color: var(--c-err);
  }

  .hint {
    color: var(--c-text-faint);
    font-size: var(--fs-xs);
  }
</style>
