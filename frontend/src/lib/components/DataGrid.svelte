<script lang="ts">
  import type { Column } from '#lib/api/datasets.js';
  import Icon from '#lib/components/Icon.svelte';
  import { cellDisplay, cellText, kindOfType } from '#lib/explore/columns.js';
  import type { RowStore } from '#lib/explore/rows.svelte.js';
  import { ROW_HEIGHT, visibleWindow } from '#lib/explore/virtual.js';
  import { t } from '#lib/i18n/index.svelte.js';

  let {
    columns,
    store,
    sort,
    desc,
    resetKey,
    onsort,
    onrange = undefined
  }: {
    columns: Column[];
    store: RowStore;
    sort: string | null;
    desc: boolean;
    /** Changes when the query changes, so the table jumps back to the top. */
    resetKey: string;
    onsort: (column: string) => void;
    /** Told which rows are on screen (1-based, inclusive) so the page can say so. */
    onrange?: (first: number, last: number) => void;
  } = $props();

  const HEADER = 40;
  const INDEX_W = 88;
  const COLUMN_W = 176;

  let scroller = $state<HTMLDivElement | null>(null);
  let scrollTop = $state(0);
  let height = $state(480);

  const total = $derived(store.total ?? 0);
  const win = $derived(
    visibleWindow({
      scrollTop,
      viewport: Math.max(0, height - HEADER),
      total,
      rowHeight: ROW_HEIGHT
    })
  );
  const indexes = $derived(Array.from({ length: win.to - win.from }, (_, i) => win.from + i));
  const kinds = $derived(columns.map((c) => kindOfType(c.type)));
  const template = $derived(`${INDEX_W}px repeat(${columns.length}, ${COLUMN_W}px)`);
  const width = $derived(INDEX_W + columns.length * COLUMN_W);

  // Ask for the rows near the screen, but not for every row a fast drag of the scrollbar crosses.
  $effect(() => {
    const [from, to] = [win.from, win.to];
    const id = setTimeout(() => store.want(from, to), 60);
    return () => clearTimeout(id);
  });

  $effect(() => {
    if (total > 0) onrange?.(win.firstVisible + 1, Math.max(win.firstVisible + 1, win.lastVisible));
  });

  $effect(() => {
    void resetKey;
    if (scroller) scroller.scrollTop = 0;
    scrollTop = 0;
  });

  const ariaSort = (name: string): 'ascending' | 'descending' | 'none' =>
    sort === name ? (desc ? 'descending' : 'ascending') : 'none';
</script>

<!-- A scrollable area must be reachable by keyboard, or its content cannot be scrolled without a mouse. -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div
  class="scroller"
  bind:this={scroller}
  bind:clientHeight={height}
  onscroll={(event) => (scrollTop = event.currentTarget.scrollTop)}
  tabindex="0"
  role="region"
  aria-label={t('explore.grid.label')}
>
  <div
    class="table"
    role="table"
    aria-rowcount={total + 1}
    aria-colcount={columns.length + 1}
    style:width={`${width}px`}
    style:--cols={template}
    style:--row-h={`${ROW_HEIGHT}px`}
    style:--head-h={`${HEADER}px`}
  >
    <div class="head" role="row">
      <div class="cell index" role="columnheader">{t('explore.grid.row')}</div>
      {#each columns as column, i (column.name)}
        <div
          class="cell"
          class:num={kinds[i] === 'numeric'}
          role="columnheader"
          aria-sort={ariaSort(column.name)}
        >
          <button
            type="button"
            class="sort"
            title={t('explore.grid.sort', { column: column.name })}
            onclick={() => onsort(column.name)}
          >
            <span class="name">{column.name}</span>
            {#if sort === column.name}
              <Icon name={desc ? 'arrow-down' : 'arrow-up'} size={14} />
            {/if}
          </button>
        </div>
      {/each}
    </div>

    <div class="body" style:height={`${win.spacer}px`}>
      <div class="window" style:height={`${Math.min(Math.max(0, height - HEADER), win.spacer)}px`}>
        <div class="rows" style:transform={`translateY(${-win.shift}px)`}>
          {#each indexes as index (index)}
            {@const row = store.rowAt(index)}
            <div class="row" role="row" aria-rowindex={index + 2}>
              <div class="cell index" role="cell">{index + 1}</div>
              {#each columns as column, c (column.name)}
                <div class="cell" class:num={kinds[c] === 'numeric'} role="cell">
                  {#if row === undefined}
                    <span class="wait" aria-hidden="true"></span>
                  {:else if row[c] === null || row[c] === undefined}
                    <span class="null">{t('explore.null')}</span>
                  {:else}
                    <span class="text" title={cellText(row[c])}>
                      {cellDisplay(row[c], column.type)}
                    </span>
                  {/if}
                </div>
              {/each}
            </div>
          {/each}
        </div>
      </div>
    </div>
  </div>
</div>

<style>
  .scroller {
    flex: 1;
    min-height: 16rem;
    overflow: auto;
    border: 1px solid var(--c-line-strong);
    border-radius: var(--r-2);
    background: var(--c-surface);
  }

  .table {
    position: relative;
    min-width: 100%;
  }

  .head {
    position: sticky;
    top: 0;
    z-index: 2;
    display: grid;
    grid-template-columns: var(--cols);
    height: var(--head-h);
    border-bottom: 1px solid var(--c-line-strong);
    background: var(--c-surface);
  }

  .body {
    position: relative;
  }

  .window {
    position: sticky;
    top: var(--head-h);
    /* clip, not hidden: hidden would make this the scroll container and stop the row-number
       column from sticking to the left edge */
    overflow: clip;
  }

  .row {
    display: grid;
    grid-template-columns: var(--cols);
    height: var(--row-h);
    border-bottom: 1px solid var(--c-line);
  }

  .cell {
    display: flex;
    align-items: center;
    min-width: 0;
    padding: 0 var(--s-3);
    overflow: hidden;
  }

  .cell.num {
    justify-content: flex-end;
    text-align: right;
  }

  .cell.index {
    position: sticky;
    left: 0;
    z-index: 1;
    justify-content: flex-end;
    background: var(--c-surface);
    border-right: 1px solid var(--c-line);
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }

  .head .cell {
    padding: 0;
  }

  .head .cell.index {
    padding: 0 var(--s-3);
    font-weight: 600;
  }

  .sort {
    display: flex;
    align-items: center;
    gap: var(--s-1);
    width: 100%;
    height: 100%;
    padding: 0 var(--s-3);
    border: 0;
    background: transparent;
    color: var(--c-text-muted);
    font: inherit;
    font-size: var(--fs-xs);
    font-weight: 600;
    cursor: pointer;
  }

  .cell.num .sort {
    justify-content: flex-end;
  }

  .sort:hover {
    background: var(--c-ground);
    color: var(--c-text);
  }

  .head [aria-sort='ascending'] .sort,
  .head [aria-sort='descending'] .sort {
    color: var(--c-text);
  }

  .name,
  .text {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .null {
    color: var(--c-text-faint);
    font-style: italic;
  }

  .wait {
    display: block;
    width: 60%;
    height: 10px;
    border-radius: var(--r-1);
    background: var(--c-line);
  }
</style>
