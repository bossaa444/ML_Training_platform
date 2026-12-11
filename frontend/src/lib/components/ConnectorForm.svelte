<script lang="ts">
  import { createConnector, type Connector, type ServerFile } from '#lib/api/connectors.js';
  import { ApiError } from '#lib/api/client.js';
  import Icon from '#lib/components/Icon.svelte';
  import { describeError } from '#lib/errors.js';
  import { t } from '#lib/i18n/index.svelte.js';
  import { projects } from '#lib/projects.svelte.js';
  import {
    buildInput,
    DIALECTS,
    emptyForm,
    fileKey,
    isDatabaseFile,
    KINDS,
    missingField,
    PAGINGS,
    type Pair
  } from '#lib/connectors/form.js';

  let {
    files,
    onsaved,
    oncancel
  }: { files: ServerFile[]; onsaved: (connector: Connector) => void; oncancel: () => void } =
    $props();

  let form = $state(emptyForm());
  let saving = $state(false);
  let failure = $state<string | null>(null);
  let tried = $state(false);

  const databaseFiles = $derived(files.filter(isDatabaseFile));
  const missing = $derived(missingField(form));

  function addRow(rows: Pair[]) {
    rows.push({ key: '', value: '' });
  }

  async function save() {
    tried = true;
    if (missing) return;
    saving = true;
    failure = null;
    try {
      if (projects.current === null) throw new ApiError(422, 'project.required');
      onsaved(await createConnector(buildInput($state.snapshot(form)), projects.current));
    } catch (error) {
      failure = describeError(error);
    } finally {
      saving = false;
    }
  }
</script>

<form
  class="form"
  aria-labelledby="h-new"
  onsubmit={(event) => {
    event.preventDefault();
    void save();
  }}
>
  <h2 id="h-new">{t('connectors.form.title')}</h2>

  <fieldset class="kinds">
    <legend>{t('connectors.form.kind')}</legend>
    {#each KINDS as kind (kind)}
      <label class="choice">
        <input type="radio" name="kind" value={kind} bind:group={form.kind} />
        <span>{t(`connectors.kind.${kind}`)}</span>
      </label>
    {/each}
  </fieldset>

  <label class="field">
    <span>{t('connectors.form.name')}</span>
    <input type="text" bind:value={form.name} maxlength="255" autocomplete="off" />
  </label>

  {#if form.kind === 'database'}
    <label class="field">
      <span>{t('connectors.form.db.dialect')}</span>
      <select bind:value={form.dialect}>
        {#each DIALECTS as dialect (dialect)}
          <option value={dialect}>{dialect === 'sqlite' ? 'SQLite' : dialect}</option>
        {/each}
      </select>
    </label>

    {#if form.dialect === 'sqlite'}
      <label class="field">
        <span>{t('connectors.form.db.file')}</span>
        <select bind:value={form.sqliteFile}>
          <option value="">{t('connectors.form.db.file.choose')}</option>
          {#each databaseFiles as file (fileKey(file))}
            <option value={fileKey(file)}>{file.path}</option>
          {/each}
        </select>
        {#if databaseFiles.length === 0}
          <span class="hint">{t('connectors.form.db.file.none')}</span>
        {/if}
      </label>
    {:else}
      <div class="row">
        <label class="field">
          <span>{t('connectors.form.db.host')}</span>
          <input type="text" bind:value={form.host} autocomplete="off" />
        </label>
        <label class="field narrow">
          <span>{t('connectors.form.db.port')}</span>
          <input type="number" min="1" max="65535" bind:value={form.port} />
        </label>
      </div>
      <label class="field">
        <span>{t('connectors.form.db.database')}</span>
        <input type="text" bind:value={form.database} autocomplete="off" />
      </label>
      <div class="row">
        <label class="field">
          <span>{t('connectors.form.db.username')}</span>
          <input type="text" bind:value={form.username} autocomplete="off" />
        </label>
        <label class="field">
          <span>{t('connectors.form.db.password')}</span>
          <input type="password" bind:value={form.password} autocomplete="new-password" />
          <span class="hint">{t('connectors.form.db.password.help')}</span>
        </label>
      </div>
    {/if}

    <label class="field">
      <span>{t('connectors.form.db.query')}</span>
      <textarea rows="5" bind:value={form.query} spellcheck="false" class="code"></textarea>
      <span class="hint">{t('connectors.form.db.query.help')}</span>
    </label>
  {:else if form.kind === 'rest_api'}
    <label class="field">
      <span>{t('connectors.form.rest.url')}</span>
      <input type="url" bind:value={form.url} autocomplete="off" placeholder="https://" />
      <span class="hint">{t('connectors.form.rest.url.help')}</span>
    </label>
    <label class="field">
      <span>{t('connectors.form.rest.records')}</span>
      <input type="text" bind:value={form.recordsPath} autocomplete="off" />
      <span class="hint">{t('connectors.form.rest.records.help')}</span>
    </label>

    <label class="field">
      <span>{t('connectors.form.rest.paging')}</span>
      <select bind:value={form.paging}>
        {#each PAGINGS as paging (paging)}
          <option value={paging}>{t(`connectors.form.rest.paging.${paging}`)}</option>
        {/each}
      </select>
    </label>
    {#if form.paging !== 'none'}
      <div class="row">
        <label class="field">
          <span>{t('connectors.form.rest.sizeParam')}</span>
          <input type="text" bind:value={form.sizeParam} placeholder="limit" />
        </label>
        <label class="field narrow">
          <span>{t('connectors.form.rest.pageSize')}</span>
          <input type="number" min="1" max="100000" bind:value={form.pageSize} />
        </label>
        {#if form.paging === 'page'}
          <label class="field">
            <span>{t('connectors.form.rest.pageParam')}</span>
            <input type="text" bind:value={form.pageParam} />
          </label>
        {:else if form.paging === 'offset'}
          <label class="field">
            <span>{t('connectors.form.rest.offsetParam')}</span>
            <input type="text" bind:value={form.offsetParam} />
          </label>
        {:else}
          <label class="field">
            <span>{t('connectors.form.rest.cursorParam')}</span>
            <input type="text" bind:value={form.cursorParam} />
          </label>
          <label class="field">
            <span>{t('connectors.form.rest.cursorPath')}</span>
            <input type="text" bind:value={form.cursorPath} placeholder="meta.next" />
          </label>
        {/if}
      </div>
    {/if}

    {#each [{ id: 'headers', rows: form.headers }, { id: 'params', rows: form.secretParams }] as group (group.id)}
      <fieldset class="pairs">
        <legend>{t(`connectors.form.rest.${group.id}`)}</legend>
        <p class="hint">{t(`connectors.form.rest.${group.id}.help`)}</p>
        {#each group.rows as row, i (i)}
          <div class="pair">
            <input
              type="text"
              bind:value={row.key}
              aria-label={`${t(`connectors.form.rest.${group.id}`)}: ${t('connectors.form.rest.name')} ${i + 1}`}
              autocomplete="off"
            />
            <input
              type="password"
              bind:value={row.value}
              aria-label={`${t(`connectors.form.rest.${group.id}`)}: ${t('connectors.form.rest.value')} ${i + 1}`}
              autocomplete="new-password"
            />
          </div>
        {/each}
        <button type="button" class="btn small" onclick={() => addRow(group.rows)}>
          <Icon name="plus" size={16} />
          {t('connectors.form.rest.addRow')}
        </button>
      </fieldset>
    {/each}
  {:else}
    <label class="field">
      <span>{t('connectors.form.file')}</span>
      <select bind:value={form.file}>
        <option value="">{t('connectors.form.file.choose')}</option>
        {#each files.filter((f) => !isDatabaseFile(f)) as file (fileKey(file))}
          <option value={fileKey(file)}>{file.path}</option>
        {/each}
      </select>
      {#if files.filter((f) => !isDatabaseFile(f)).length === 0}
        <span class="hint">{t('connectors.form.file.none')}</span>
      {/if}
    </label>
    <label class="field">
      <span>{t('connectors.form.sheet')}</span>
      <input type="text" bind:value={form.sheet} autocomplete="off" />
      <span class="hint">{t('connectors.form.sheet.help')}</span>
    </label>
  {/if}

  {#if tried && missing}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {t(`connectors.missing.${missing}`)}
    </p>
  {/if}
  {#if failure}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {failure}
    </p>
  {/if}

  <div class="actions">
    <button type="submit" class="btn btn-primary" disabled={saving}>
      {saving ? t('connectors.form.saving') : t('connectors.form.save')}
    </button>
    <button type="button" class="btn" onclick={oncancel}>{t('jobs.cancel')}</button>
  </div>
</form>

<style>
  .form {
    display: flex;
    flex-direction: column;
    gap: var(--s-4);
    max-width: 44rem;
    margin-bottom: var(--s-6);
    padding: var(--s-4);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .kinds {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-4);
    margin: 0;
    padding: 0;
    border: 0;
  }

  .kinds legend,
  .pairs legend {
    padding: 0;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    font-weight: 600;
  }

  .kinds legend {
    width: 100%;
    margin-bottom: var(--s-1);
  }

  .choice {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    cursor: pointer;
  }

  .field {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: var(--s-1);
    min-width: 0;
  }

  .field.narrow {
    flex: 0 0 11rem;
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

  input[type='text'],
  input[type='url'],
  input[type='number'],
  input[type='password'],
  select,
  textarea {
    min-height: 2.25rem;
    padding: var(--s-1) var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .code {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--fs-sm);
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-3);
  }

  .pairs {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    margin: 0;
    padding: 0;
    border: 0;
  }

  .pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: var(--s-2);
  }

  .small {
    align-self: flex-start;
    min-height: 1.75rem;
    padding: 0 var(--s-3);
  }

  .problem {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .actions {
    display: flex;
    gap: var(--s-2);
  }
</style>
