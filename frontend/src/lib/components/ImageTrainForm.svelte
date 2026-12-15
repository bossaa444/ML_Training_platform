<script lang="ts">
  import { untrack } from 'svelte';
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { getImageProfile, type DatasetDetail, type Version } from '#lib/api/datasets.js';
  import {
    createImageRun,
    getTrainingSystem,
    listModels,
    type ModelInfo,
    type ParamSpec,
    type TrainingSystem
  } from '#lib/api/training.js';
  import Icon from '#lib/components/Icon.svelte';
  import IdBand from '#lib/components/IdBand.svelte';
  import ParamField from '#lib/components/ParamField.svelte';
  import { describeError, toErrorInfo } from '#lib/errors.js';
  import { formatCount } from '#lib/format.js';
  import { has, localeTag, t } from '#lib/i18n/index.svelte.js';
  import { changedParams, modelName } from '#lib/training/models.js';

  type Device = 'auto' | 'cpu' | 'gpu';

  let { detail, version }: { detail: DatasetDetail; version: Version } = $props();

  const TASK = 'image_classification';
  const tag = $derived(localeTag());

  let models = $state<ModelInfo[]>([]);
  let modelsFailed = $state(false);
  let system = $state<TrainingSystem | null>(null);
  // false only when the server says there are no labels; unknown is not a reason to block
  let labeled = $state(true);
  let images = $state<number | null>(null);

  $effect(() => {
    void listModels(TASK)
      .then((list) => {
        models = list;
        modelsFailed = false;
        if (!list.some((m) => m.id === untrack(() => model))) {
          model = (list.find((m) => m.id === 'resnet18') ?? list[0])?.id ?? '';
        }
      })
      .catch(() => (modelsFailed = true));
    void getTrainingSystem()
      .then((s) => (system = s))
      .catch(() => {});
  });

  $effect(() => {
    const id = detail.id;
    const number = version.version;
    void getImageProfile(id, number)
      .then((state) => {
        if (state.status !== 'ready' || !state.profile) return;
        labeled = state.profile.labeled;
        images = state.profile.images;
      })
      .catch(() => {});
  });

  // ---- model and its parameters -----------------------------------------------------------

  let model = $state('');
  let paramValues = $state<Record<string, unknown>>({});

  const picked = $derived(models.find((m) => m.id === model) ?? null);
  const specs = $derived<ParamSpec[]>(picked?.params[TASK] ?? []);
  const defaults = $derived(picked?.defaults[TASK] ?? {});

  $effect(() => {
    const fresh = $state.snapshot(defaults);
    untrack(() => (paramValues = structuredClone(fresh)));
  });

  function problemWith(spec: ParamSpec, value: unknown): boolean {
    if (spec.kind !== 'int' && spec.kind !== 'float') return false;
    if (typeof value !== 'number' || !Number.isFinite(value)) return true;
    if (spec.kind === 'int' && !Number.isInteger(value)) return true;
    if (spec.min !== null && value < spec.min) return true;
    if (spec.max !== null && value > spec.max) return true;
    return false;
  }

  const labelOf = (spec: ParamSpec) =>
    has(`train.param.${spec.name}`) ? t(`train.param.${spec.name}`) : spec.name;
  const helpOf = (spec: ParamSpec) =>
    has(`train.param.${spec.name}.help`) ? t(`train.param.${spec.name}.help`) : undefined;
  const choiceLabel = (spec: ParamSpec) => (choice: string) =>
    has(`train.param.${spec.name}.${choice}`) ? t(`train.param.${spec.name}.${choice}`) : choice;

  const badSpecs = $derived(specs.filter((s) => problemWith(s, paramValues[s.name])));

  // ---- device, hold-out, seed -------------------------------------------------------------

  let device = $state<Device>('auto');
  let testPercent = $state(20);
  let seed = $state(42);

  const gpus = $derived(system?.gpus ?? []);
  const gpuOff = $derived(system?.gpu_mode === 'off');
  const gpuUsable = $derived(gpus.length > 0 && !gpuOff);
  const onCpu = $derived(device === 'cpu' || (device === 'auto' && !gpuUsable));
  const torchMissing = $derived(system !== null && system.torch === null);

  // ---- sending it -------------------------------------------------------------------------

  let submitting = $state(false);
  let failure = $state<string | null>(null);
  let missing = $state<{ model: string; command: string } | null>(null);
  let copied = $state(false);

  const canStart = $derived(
    labeled &&
      !torchMissing &&
      Boolean(model) &&
      badSpecs.length === 0 &&
      testPercent >= 5 &&
      testPercent <= 50 &&
      !submitting
  );

  async function start() {
    submitting = true;
    failure = null;
    missing = null;
    copied = false;
    try {
      const created = await createImageRun({
        dataset_id: detail.id,
        version: version.version,
        model,
        params: changedParams($state.snapshot(paramValues), $state.snapshot(defaults)),
        test_size: testPercent / 100,
        seed,
        ...(device === 'auto' ? {} : { use_gpu: device === 'gpu' })
      });
      await goto(
        resolve('/experiments/[id]/runs/[run]', {
          id: String(created.experiment_id),
          run: String(created.run_id)
        })
      );
    } catch (error) {
      const info = toErrorInfo(error);
      if (info.code === 'training.pretrained_missing' && typeof info.params.command === 'string') {
        missing = {
          model: typeof info.params.model === 'string' ? info.params.model : model,
          command: info.params.command
        };
      } else {
        failure = describeError(error);
      }
    } finally {
      submitting = false;
    }
  }

  async function copyCommand() {
    if (!missing) return;
    try {
      await navigator.clipboard.writeText(missing.command);
      copied = true;
    } catch {
      copied = false;
    }
  }
</script>

<header class="head">
  <h1>{t('images.train.title')}</h1>
  <p class="muted">
    <IdBand kind="DS" n={detail.id} name={detail.name} />
    · v{version.version}
    {#if images !== null}· {formatCount(images, tag)}{/if}
  </p>
</header>

{#if !labeled}
  <p class="problem" role="alert">
    <Icon name="alert" size={18} />
    {t('images.train.needsLabels')}
    <a href={resolve('/datasets/[id]', { id: String(detail.id) })}>{t('prepare.back')}</a>
  </p>
{:else}
  <p class="muted measure intro">{t('images.train.help')}</p>

  {#if torchMissing}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {t('images.train.torchMissing')}
    </p>
  {/if}

  {#if modelsFailed}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {t('explore.loadError')}
    </p>
  {/if}

  <form
    class="form"
    onsubmit={(event) => {
      event.preventDefault();
      void start();
    }}
  >
    <section aria-labelledby="h-model">
      <h2 id="h-model"><span class="no">1</span> {t('train.model')}</h2>
      <fieldset class="models">
        <legend class="sr-only">{t('train.model')}</legend>
        {#each models as info (info.id)}
          <label class="model" class:picked={model === info.id}>
            <input type="radio" name="model" value={info.id} bind:group={model} />
            <span class="what">
              <span class="title">{modelName(info.id)}</span>
              <span class="muted">{t(`train.model.${info.id}`)}</span>
              {#if info.note && has(`train.note.${info.id}`)}
                <span class="note">
                  <Icon name="alert" size={16} />
                  {t(`train.note.${info.id}`)}
                </span>
              {/if}
            </span>
            {#if has(`train.complexity.${info.complexity}`)}
              <span class="level">{t(`train.complexity.${info.complexity}`)}</span>
            {/if}
          </label>
        {/each}
      </fieldset>
    </section>

    <section aria-labelledby="h-settings">
      <h2 id="h-settings"><span class="no">2</span> {t('train.settings')}</h2>

      {#if specs.length > 0}
        <div class="params">
          {#each specs as spec (spec.name)}
            <ParamField
              {spec}
              bind:value={paramValues[spec.name]}
              label={labelOf(spec)}
              help={helpOf(spec)}
              optionLabel={choiceLabel(spec)}
              invalid={badSpecs.includes(spec)}
            />
          {/each}
        </div>
        {#each badSpecs as spec (spec.name)}
          <p class="bad" role="status">
            {t('images.train.range', {
              param: labelOf(spec),
              min: spec.min ?? '–',
              max: spec.max ?? '–'
            })}
          </p>
        {/each}
        <button
          type="button"
          class="btn"
          onclick={() => (paramValues = structuredClone($state.snapshot(defaults)))}
        >
          {t('train.params.reset')}
        </button>
      {/if}

      <div class="row">
        <label class="field">
          <span>{t('train.testSize', { percent: testPercent })}</span>
          <input type="range" min="5" max="50" step="5" bind:value={testPercent} />
        </label>
        <label class="field">
          <span>{t('train.seed')}</span>
          <input type="number" min="0" max="2147483647" step="1" bind:value={seed} />
          <span class="hint">{t('train.seed.help')}</span>
        </label>
      </div>

      <label class="field device">
        <span>{t('train.param.device')}</span>
        <select bind:value={device}>
          <option value="auto">{t('train.param.device.auto')}</option>
          <option value="cpu">{t('train.param.device.cpu')}</option>
          <option value="gpu" disabled={!gpuUsable}>{t('train.param.device.gpu')}</option>
        </select>
      </label>
      {#if gpus.length > 0}
        <ul class="gpus">
          {#each gpus as gpu (gpu.name)}
            <li>{t('images.train.gpuFound', { name: gpu.name })}</li>
          {/each}
        </ul>
        {#if gpuOff}<p class="muted">{t('images.train.gpuOff')}</p>{/if}
      {:else if system}
        <p class="muted">{t('images.train.noGpu')}</p>
      {/if}
      {#if onCpu}
        <p class="note">
          <Icon name="alert" size={16} />
          {t('images.train.cpuSlow')}
        </p>
      {/if}
    </section>

    {#if missing}
      <div class="problem" role="alert">
        <p>
          <Icon name="alert" size={18} />
          {t('images.train.pretrainedMissing', { model: modelName(missing.model) })}
        </p>
        <div class="command">
          <code>{missing.command}</code>
          <button type="button" class="btn" onclick={() => void copyCommand()}>
            {copied ? t('images.train.copied') : t('images.train.copy')}
          </button>
        </div>
      </div>
    {/if}

    {#if failure}
      <p class="problem" role="alert">
        <Icon name="alert" size={18} />
        {failure}
      </p>
    {/if}

    <div class="actions">
      <button type="submit" class="btn btn-primary" disabled={!canStart}>
        {submitting ? t('train.starting') : t('train.start')}
      </button>
    </div>
  </form>
{/if}

<style>
  .muted {
    color: var(--c-text-muted);
  }

  .head {
    margin-bottom: var(--s-3);
  }

  .head p {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    margin-top: var(--s-1);
  }

  .intro {
    margin-bottom: var(--s-4);
  }

  .problem {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    max-width: 52rem;
    margin-bottom: var(--s-4);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .problem p {
    display: flex;
    align-items: center;
    gap: var(--s-2);
  }

  .command {
    display: flex;
    flex: 1 0 100%;
    align-items: center;
    gap: var(--s-3);
  }

  .command code {
    flex: 1;
    min-width: 0;
    padding: var(--s-2) var(--s-3);
    border: 1px solid var(--c-line);
    border-radius: var(--r-1);
    background: var(--c-surface);
    color: var(--c-text);
    overflow-wrap: anywhere;
    user-select: all;
  }

  .form {
    display: flex;
    flex-direction: column;
    gap: var(--s-6);
    max-width: 52rem;
  }

  section h2 {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    margin-bottom: var(--s-3);
  }

  .no {
    display: inline-grid;
    place-items: center;
    width: 1.5rem;
    height: 1.5rem;
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-1);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .models {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    margin: 0;
    padding: 0;
    border: 0;
  }

  .model {
    display: flex;
    align-items: flex-start;
    gap: var(--s-3);
    padding: var(--s-3);
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    background: var(--c-surface);
    cursor: pointer;
  }

  .model.picked {
    border-color: var(--c-select);
    background: var(--c-select-tint);
    outline: 1px solid var(--c-select);
    outline-offset: -1px;
  }

  .what {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
  }

  .title {
    font-weight: 600;
  }

  .level {
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
    white-space: nowrap;
  }

  .note {
    display: flex;
    align-items: flex-start;
    gap: var(--s-2);
    margin-top: var(--s-2);
    color: var(--c-warn);
    font-size: var(--fs-xs);
  }

  .params {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr));
    gap: var(--s-3);
    margin-bottom: var(--s-3);
  }

  .bad {
    margin-bottom: var(--s-2);
    color: var(--c-err);
    font-size: var(--fs-xs);
  }

  .row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
    gap: var(--s-4);
    margin: var(--s-4) 0 var(--s-3);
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

  .field.device {
    max-width: 16rem;
  }

  select,
  input[type='number'] {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .hint {
    color: var(--c-text-faint);
    font-size: var(--fs-xs);
  }

  .gpus {
    margin: var(--s-2) 0 0;
    padding: 0;
    list-style: none;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .actions {
    padding-bottom: var(--s-6);
  }
</style>
