import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from './client';
import { isAbort, isCsvName, listDatasets, uploadCsv } from './datasets';

class FakeXHR {
  static last: FakeXHR;
  method = '';
  url = '';
  headers: Record<string, string> = {};
  body: unknown = null;
  status = 0;
  responseText = '';
  aborted = false;
  upload: { onprogress: ((e: unknown) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;

  constructor() {
    FakeXHR.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: unknown) {
    this.body = body;
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  respond(status: number, body: unknown) {
    this.status = status;
    this.responseText = typeof body === 'string' ? body : JSON.stringify(body);
    this.onload?.();
  }
}

beforeEach(() => vi.stubGlobal('XMLHttpRequest', FakeXHR));
afterEach(() => vi.unstubAllGlobals());

const file = new File(['a,b\n1,2\n'], 'weld results.csv');

describe('uploadCsv', () => {
  it('posts the file itself as the body, with its name and encoding in the query', () => {
    void uploadCsv(file, { encoding: 'cp874', projectId: 1 });

    const xhr = FakeXHR.last;
    expect(xhr.method).toBe('POST');
    const url = new URL(xhr.url, 'http://x');
    expect(url.pathname).toBe('/api/datasets/upload');
    expect(url.searchParams.get('filename')).toBe('weld results.csv');
    expect(url.searchParams.get('encoding')).toBe('cp874');
    expect(url.searchParams.get('project_id')).toBe('1');
    expect(xhr.body).toBe(file); // the File, not a copy read into memory
    expect(xhr.headers['Content-Type']).toBe('text/csv');
  });

  it('defaults to automatic encoding', () => {
    void uploadCsv(file, { projectId: 1 });

    expect(new URL(FakeXHR.last.url, 'http://x').searchParams.get('encoding')).toBe('auto');
  });

  it('passes through Thai file names unharmed', () => {
    void uploadCsv(new File(['x'], 'ข้อมูลเครื่องจักร.csv'), { projectId: 1 });

    expect(new URL(FakeXHR.last.url, 'http://x').searchParams.get('filename')).toBe(
      'ข้อมูลเครื่องจักร.csv'
    );
  });

  it('reports progress', () => {
    const seen: [number, number][] = [];
    void uploadCsv(file, { projectId: 1, onProgress: (l, t) => seen.push([l, t]) });

    FakeXHR.last.upload.onprogress?.({ lengthComputable: true, loaded: 5, total: 20 });
    FakeXHR.last.upload.onprogress?.({ lengthComputable: false, loaded: 9, total: 0 });

    expect(seen).toEqual([[5, 20]]);
  });

  it('resolves with the ids the server returns', async () => {
    const promise = uploadCsv(file, { projectId: 1 });

    FakeXHR.last.respond(202, { dataset_id: 3, version_id: 4, job_id: 5 });

    await expect(promise).resolves.toEqual({ dataset_id: 3, version_id: 4, job_id: 5 });
  });

  it('turns an error response into an ApiError with its code and params', async () => {
    const promise = uploadCsv(file, { projectId: 1 });

    FakeXHR.last.respond(413, { code: 'dataset.too_large', params: { limit_bytes: 100 } });

    const error = await promise.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 413,
      code: 'dataset.too_large',
      params: { limit_bytes: 100 }
    });
  });

  it('uses a generic code when the error body is not JSON', async () => {
    const promise = uploadCsv(file, { projectId: 1 });

    FakeXHR.last.respond(502, '<html>Bad Gateway</html>');

    await expect(promise).rejects.toMatchObject({ status: 502, code: 'api.error' });
  });

  it('reports an unreachable server as a code', async () => {
    const promise = uploadCsv(file, { projectId: 1 });

    FakeXHR.last.onerror?.();

    await expect(promise).rejects.toMatchObject({ status: 0, code: 'api.unreachable' });
  });

  it('aborts the request when the signal fires and rejects as an abort', async () => {
    const controller = new AbortController();
    const promise = uploadCsv(file, { projectId: 1, signal: controller.signal });

    controller.abort();

    const error = await promise.catch((e: unknown) => e);
    expect(FakeXHR.last.aborted).toBe(true);
    expect(isAbort(error)).toBe(true);
  });

  it('does not start when it is already cancelled', async () => {
    const controller = new AbortController();
    controller.abort();

    const error = await uploadCsv(file, { projectId: 1, signal: controller.signal }).catch(
      (e: unknown) => e
    );

    expect(isAbort(error)).toBe(true);
  });
});

describe('listDatasets', () => {
  it('asks for a page', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue({ ok: true, json: async () => ({ items: [], total: 0 }) });
    vi.stubGlobal('fetch', fetchMock);

    await listDatasets(20, 40);

    expect(fetchMock).toHaveBeenCalledWith('/api/datasets?limit=20&offset=40', undefined);
  });
});

describe('isCsvName', () => {
  it.each([
    ['a.csv', true],
    ['A.CSV', true],
    ['report final.Csv', true],
    ['a.csv.exe', false],
    ['a.xlsx', false],
    ['csv', false]
  ])('%s', (name, expected) => {
    expect(isCsvName(name)).toBe(expected);
  });
});
