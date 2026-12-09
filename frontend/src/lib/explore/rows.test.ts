import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { RowsPage, RowsQuery } from '#lib/api/datasets.js';
import { BLOCK, RowStore } from './rows.svelte';

const TOTAL = 1_000;
const settle = () => new Promise((r) => setTimeout(r, 0));

/** A fake server of numbered rows whose answers the test releases by hand. */
function server() {
  const calls: { query: RowsQuery; resolve: () => void; reject: (e: unknown) => void }[] = [];
  const fetchRows = vi.fn(
    (query: RowsQuery) =>
      new Promise<RowsPage>((resolve, reject) => {
        calls.push({
          query,
          reject,
          resolve: () =>
            resolve({
              columns: ['n'],
              total: TOTAL,
              rows: Array.from({ length: Math.min(query.limit, TOTAL - query.offset) }, (_, i) => [
                query.offset + i
              ])
            })
        });
      })
  );
  return { calls, fetchRows };
}

const plain = { sort: null, desc: false, filters: [] };

describe('RowStore', () => {
  it('asks for the first block when started and reports the total', async () => {
    const { calls, fetchRows } = server();
    const store = new RowStore({ fetchRows });

    store.reset(plain);
    expect(calls.map((c) => c.query.offset)).toEqual([0]);
    expect(store.total).toBeNull();

    calls[0].resolve();
    await settle();

    expect(store.total).toBe(TOTAL);
    expect(store.rowAt(0)).toEqual([0]);
    expect(store.rowAt(BLOCK - 1)).toEqual([BLOCK - 1]);
    expect(store.rowAt(BLOCK)).toBeUndefined();
  });

  it('fetches only the blocks the screen needs, each once', async () => {
    const { calls, fetchRows } = server();
    const store = new RowStore({ fetchRows });
    store.reset(plain);
    calls[0].resolve();
    await settle();

    store.want(250, 330);
    store.want(250, 330); // asking again while they are on the way does nothing
    expect(calls.slice(1).map((c) => c.query.offset)).toEqual([200, 300]);

    calls[1].resolve();
    calls[2].resolve();
    await settle();
    store.want(250, 330);

    expect(calls).toHaveLength(3);
    expect(store.rowAt(300)).toEqual([300]);
  });

  it('does not ask for blocks beyond the last row', async () => {
    const { calls, fetchRows } = server();
    const store = new RowStore({ fetchRows });
    store.reset(plain);
    calls[0].resolve();
    await settle();

    store.want(900, 5_000);

    expect(calls.slice(1).map((c) => c.query.offset)).toEqual([100 * 9]);
  });

  it('forgets everything on a new sort and ignores answers to the old one', async () => {
    const { calls, fetchRows } = server();
    const store = new RowStore({ fetchRows });
    store.reset(plain);
    store.reset({ sort: 'n', desc: true, filters: [] });

    calls[0].resolve(); // the answer to the first query arrives late
    await settle();
    expect(store.total).toBeNull();
    expect(store.rowAt(0)).toBeUndefined();

    calls[1].resolve();
    await settle();
    expect(store.total).toBe(TOTAL);
    expect(calls[1].query).toMatchObject({ sort: 'n', desc: true, offset: 0 });
  });

  it('sends the filters with every block', async () => {
    const { calls, fetchRows } = server();
    const store = new RowStore({ fetchRows });
    const filters = [{ column: 'n', op: 'gt' as const, value: '5' }];

    store.reset({ ...plain, filters });

    expect(calls[0].query.filters).toEqual(filters);
  });

  it('keeps an error until asked to retry, and does not loop', async () => {
    const { calls, fetchRows } = server();
    const store = new RowStore({ fetchRows });
    store.reset(plain);

    calls[0].reject(new ApiError(422, 'dataset.filter_invalid'));
    await settle();
    expect(store.error?.code).toBe('dataset.filter_invalid');
    store.want(0, 100);
    expect(calls).toHaveLength(1);

    store.retry();
    expect(store.error).toBeNull();
    expect(calls).toHaveLength(2);
  });
});
