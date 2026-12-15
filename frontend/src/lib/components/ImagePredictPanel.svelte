<script lang="ts">
  import { onDestroy } from 'svelte';
  import { isAbort } from '#lib/api/datasets.js';
  import { predictImage, type ImagePrediction, type ServedModel } from '#lib/api/serving.js';
  import Icon from '#lib/components/Icon.svelte';
  import ImageDropZone from '#lib/components/ImageDropZone.svelte';
  import ProbabilityBars from '#lib/components/ProbabilityBars.svelte';
  import { describeError } from '#lib/errors.js';
  import { formatBytes } from '#lib/format.js';
  import { localeTag, t } from '#lib/i18n/index.svelte.js';
  import { checkPredictImage, MAX_PREDICT_IMAGE_BYTES } from '#lib/images.js';

  let { runId, model }: { runId: number; model: ServedModel } = $props();

  const maxTop = $derived(Math.max(1, Math.min(10, model.classes?.length ?? 10)));
  let chosenTop = $state(3);
  const topK = $derived(Math.min(chosenTop, maxTop));

  let file = $state<File | null>(null);
  let previewUrl = $state<string | null>(null);
  let result = $state<ImagePrediction | null>(null);
  let loading = $state(false);
  let problem = $state<string | null>(null);
  let retryable = $state(false);
  let controller: AbortController | null = null;

  function clearPreview() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
  }

  async function run() {
    if (!file) return;
    controller?.abort();
    const mine = new AbortController();
    controller = mine;
    loading = true;
    problem = null;
    retryable = false;
    result = null;
    try {
      const found = await predictImage(runId, file, topK, mine.signal);
      if (controller === mine) result = found;
    } catch (error) {
      if (isAbort(error) || controller !== mine) return;
      problem = describeError(error);
      retryable = true;
    } finally {
      if (controller === mine) loading = false;
    }
  }

  function choose(next: File) {
    controller?.abort();
    controller = null;
    loading = false;
    result = null;
    retryable = false;
    const refused = checkPredictImage(next);
    if (refused === 'notImage') {
      problem = t('images.predict.notImage');
      return;
    }
    if (refused === 'tooLarge') {
      problem = t('images.predict.tooLarge', {
        size: formatBytes(next.size, localeTag()),
        max: formatBytes(MAX_PREDICT_IMAGE_BYTES, localeTag())
      });
      return;
    }
    problem = null;
    clearPreview();
    file = next;
    previewUrl = URL.createObjectURL(next);
    void run();
  }

  function paste(event: ClipboardEvent) {
    const found = Array.from(event.clipboardData?.files ?? []).find((f) =>
      f.type.startsWith('image/')
    );
    if (found) {
      event.preventDefault();
      choose(found);
    }
  }

  onDestroy(() => {
    controller?.abort();
    clearPreview();
  });
</script>

<svelte:window onpaste={paste} />

<section aria-labelledby="h-one">
  <h2 id="h-one">{t('images.predict.one')}</h2>
  <ImageDropZone onfile={choose} hasFile={file !== null} />

  {#if problem}
    <p class="problem" role="alert">
      <Icon name="alert" size={18} />
      {problem}
      {#if retryable && !loading}
        <button type="button" class="btn" onclick={() => run()}>
          {t('images.predict.submit')}
        </button>
      {/if}
    </p>
  {/if}

  {#if file && previewUrl}
    <div class="work">
      <figure>
        <img src={previewUrl} alt={t('images.predict.preview')} />
        <figcaption class="muted">{file.name}</figcaption>
      </figure>
      <div class="side">
        <label class="topk">
          <span>{t('images.predict.topK')}</span>
          <select
            value={topK}
            disabled={loading}
            onchange={(event) => {
              chosenTop = Number(event.currentTarget.value);
              void run();
            }}
          >
            {#each Array.from({ length: maxTop }, (_, i) => i + 1) as n (n)}
              <option value={n}>{n}</option>
            {/each}
          </select>
        </label>
        <div aria-live="polite">
          {#if loading}
            <p class="muted busy">
              <Icon name="spinner" size={18} />
              {t('images.predict.running')}
            </p>
          {:else if result}
            <h3>{t('images.predict.top')}</h3>
            <ProbabilityBars items={result.top} />
          {/if}
        </div>
      </div>
    </div>
  {/if}
</section>

<style>
  section {
    max-width: 52rem;
    margin-bottom: var(--s-6);
  }

  h2 {
    margin-bottom: var(--s-2);
  }

  h3 {
    margin: var(--s-3) 0 var(--s-2);
    font-size: var(--fs-md, 1rem);
  }

  .muted {
    color: var(--c-text-muted);
  }

  .problem {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-2);
    margin: var(--s-3) 0;
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--c-err);
    border-radius: var(--r-2);
    background: var(--c-err-tint);
    color: var(--c-err);
  }

  .work {
    display: grid;
    grid-template-columns: minmax(8rem, 16rem) 1fr;
    gap: var(--s-5);
    margin-top: var(--s-4);
  }

  figure {
    margin: 0;
  }

  img {
    display: block;
    max-width: 100%;
    max-height: 16rem;
    border: 1px solid var(--c-line);
    border-radius: var(--r-2);
    object-fit: contain;
  }

  figcaption {
    margin-top: var(--s-1);
    overflow: hidden;
    font-size: var(--fs-sm);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .topk {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
  }

  .topk select {
    min-height: 2.25rem;
    padding: 0 var(--s-3);
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface-raised);
    color: var(--c-text);
    font: inherit;
  }

  .busy {
    display: flex;
    align-items: center;
    gap: var(--s-2);
  }

  @media (max-width: 40rem) {
    .work {
      grid-template-columns: 1fr;
    }
  }
</style>
