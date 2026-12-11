import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { UploadOptions, UploadResult } from '#lib/api/datasets.js';
import { UploadQueue } from './uploads.svelte';

const csv = (name: string, size = 100) => new File([new Uint8Array(size)], name);
const ok: UploadResult = { dataset_id: 1, version_id: 1, job_id: 1 };

/** An upload the test finishes by hand, so the order of events is under its control. */
function manual() {
  const calls: {
    file: File;
    options: Omit<UploadOptions, 'projectId'>;
    resolve: (r: UploadResult) => void;
    reject: (e: unknown) => void;
  }[] = [];
  const upload = vi.fn(
    (file: File, options: Omit<UploadOptions, 'projectId'>) =>
      new Promise<UploadResult>((resolve, reject) => calls.push({ file, options, resolve, reject }))
  );
  return { calls, upload };
}

const settle = () => new Promise((r) => setTimeout(r, 0));

describe('UploadQueue', () => {
  it('uploads files one at a time, in order', async () => {
    const { calls, upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });

    queue.add([csv('a.csv'), csv('b.csv'), csv('c.csv')], 'auto');
    await settle();

    expect(calls.map((c) => c.file.name)).toEqual(['a.csv']);
    expect(queue.items.map((i) => i.state)).toEqual(['uploading', 'queued', 'queued']);

    calls[0].resolve(ok);
    await settle();
    expect(calls.map((c) => c.file.name)).toEqual(['a.csv', 'b.csv']);

    calls[1].resolve(ok);
    await settle();
    calls[2].resolve(ok);
    await settle();
    expect(queue.items).toEqual([]);
  });

  it('tells the page after each file arrives', async () => {
    const { calls, upload } = manual();
    const onUploaded = vi.fn();
    const queue = new UploadQueue({ upload, onUploaded });

    queue.add([csv('a.csv'), csv('b.csv')], 'auto');
    await settle();
    calls[0].resolve(ok);
    await settle();

    expect(onUploaded).toHaveBeenCalledTimes(1);
  });

  it('sends the encoding chosen when the file was added', async () => {
    const { calls, upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });

    queue.add([csv('a.csv')], 'cp874');
    queue.add([csv('b.csv')], 'gb18030');
    await settle();
    calls[0].resolve(ok);
    await settle();

    expect(calls.map((c) => c.options.encoding)).toEqual(['cp874', 'gb18030']);
  });

  it('refuses a file that is not a CSV without sending it', async () => {
    const { upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });

    queue.add([csv('notes.xlsx')], 'auto');
    await settle();

    expect(upload).not.toHaveBeenCalled();
    expect(queue.items[0]).toMatchObject({
      state: 'failed',
      error: { code: 'dataset.unsupported_type' }
    });
  });

  it('keeps a failed upload visible with its error and carries on with the next file', async () => {
    const { calls, upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });

    queue.add([csv('big.csv'), csv('small.csv')], 'auto');
    await settle();
    calls[0].reject(new ApiError(413, 'dataset.too_large', { limit_bytes: 100 }));
    await settle();

    expect(queue.items[0]).toMatchObject({
      name: 'big.csv',
      state: 'failed',
      error: { code: 'dataset.too_large', params: { limit_bytes: 100 } }
    });
    expect(calls.map((c) => c.file.name)).toEqual(['big.csv', 'small.csv']);
  });

  it('treats an unexpected error as a generic API error', async () => {
    const { calls, upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });

    queue.add([csv('a.csv')], 'auto');
    await settle();
    calls[0].reject(new Error('boom'));
    await settle();

    expect(queue.items[0].error?.code).toBe('api.error');
  });

  it('reports progress for the file being sent', async () => {
    const { calls, upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });

    queue.add([csv('a.csv', 1000)], 'auto');
    await settle();
    calls[0].options.onProgress?.(400, 1000);

    expect(queue.items[0].loaded).toBe(400);
  });

  it('cancelling an upload in progress aborts it and removes it', async () => {
    const { calls, upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });
    queue.add([csv('a.csv'), csv('b.csv')], 'auto');
    await settle();

    queue.cancel(queue.items[0].key);
    expect(calls[0].options.signal?.aborted).toBe(true);
    calls[0].reject(new DOMException('cancelled', 'AbortError'));
    await settle();

    expect(queue.items.map((i) => i.name)).toEqual(['b.csv']); // a is gone, b has started
    expect(calls.map((c) => c.file.name)).toEqual(['a.csv', 'b.csv']);
  });

  it('cancelling a waiting file just removes it', async () => {
    const { calls, upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });
    queue.add([csv('a.csv'), csv('b.csv')], 'auto');
    await settle();

    queue.cancel(queue.items[1].key);
    calls[0].resolve(ok);
    await settle();

    expect(upload).toHaveBeenCalledTimes(1);
    expect(queue.items).toEqual([]);
  });

  it('dismisses a failed item', async () => {
    const { upload } = manual();
    const queue = new UploadQueue({ upload, onUploaded: vi.fn() });
    queue.add([csv('notes.txt')], 'auto');

    queue.dismiss(queue.items[0].key);

    expect(queue.items).toEqual([]);
  });
});
