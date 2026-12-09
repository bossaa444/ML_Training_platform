import type { RowFilter, RowsPage, RowsQuery } from '#lib/api/datasets.js';
import { toErrorInfo, type ErrorInfo } from '#lib/errors.js';

export const BLOCK = 100;

export interface RowQuery {
  sort: string | null;
  desc: boolean;
  filters: RowFilter[];
}

interface Deps {
  fetchRows: (query: RowsQuery) => Promise<RowsPage>;
}

/**
 * The rows of one dataset under one sort and filter, fetched in blocks as the table scrolls.
 *
 * Only blocks near the screen are requested, and each is kept once fetched. Changing the sort or
 * the filters throws everything away: an answer that arrives for an older query is ignored.
 */
export class RowStore {
  /** Rows matching the current filters. `null` until the first answer arrives. */
  total = $state<number | null>(null);
  error = $state<ErrorInfo | null>(null);
  /** Changes whenever a block arrives, so anything reading `rowAt` is redrawn. */
  revision = $state(0);

  // Plain collections on purpose: `revision` is the one signal that tells the table to redraw,
  // so a block arriving costs one update instead of one per read.
  /* eslint-disable svelte/prefer-svelte-reactivity */
  private blocks = new Map<number, unknown[][]>();
  private pending = new Set<number>();
  /* eslint-enable svelte/prefer-svelte-reactivity */
  private generation = 0;
  private controller: AbortController | null = null;
  private query: RowQuery = { sort: null, desc: false, filters: [] };

  constructor(private readonly deps: Deps) {}

  /** Start again with a new sort or filters. */
  reset(query: RowQuery): void {
    this.query = query;
    this.generation++;
    this.controller?.abort();
    this.controller = new AbortController();
    this.blocks.clear();
    this.pending.clear();
    this.total = null;
    this.error = null;
    this.revision++;
    this.fetchBlock(0);
  }

  /** The row at `index`, or `undefined` while it is still on its way. */
  rowAt(index: number): unknown[] | undefined {
    void this.revision; // track: a block arriving must redraw the rows
    return this.blocks.get(Math.floor(index / BLOCK))?.[index % BLOCK];
  }

  /** Make sure the rows from `from` up to (not including) `to` are loaded or on their way. */
  want(from: number, to: number): void {
    if (this.error || this.total === null) return;
    const last = Math.min(to, this.total) - 1;
    for (let block = Math.floor(from / BLOCK); block <= Math.floor(last / BLOCK); block++) {
      this.fetchBlock(block);
    }
  }

  /** Try again after an error. */
  retry(): void {
    this.error = null;
    this.fetchBlock(0);
  }

  private fetchBlock(block: number): void {
    if (block < 0 || this.blocks.has(block) || this.pending.has(block)) return;
    const generation = this.generation;
    const signal = this.controller?.signal;
    this.pending.add(block);
    this.deps
      .fetchRows({
        offset: block * BLOCK,
        limit: BLOCK,
        sort: this.query.sort,
        desc: this.query.desc,
        filters: this.query.filters,
        signal
      })
      .then((page) => {
        if (generation !== this.generation) return;
        this.pending.delete(block);
        this.blocks.set(block, page.rows);
        this.total = page.total;
        this.revision++;
      })
      .catch((error: unknown) => {
        if (generation !== this.generation) return;
        this.pending.delete(block);
        this.error = toErrorInfo(error);
      });
  }
}
