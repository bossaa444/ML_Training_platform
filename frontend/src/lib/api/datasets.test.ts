import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from './client';
import {
  datasetKind,
  imageUrl,
  importImageFolder,
  isAbort,
  isCsvName,
  isImageProfile,
  isZipName,
  listDatasets,
  listImageFolders,
  uploadCsv,
  uploadImagesZip
} from './datasets';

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

describe('uploadImagesZip', () => {
  const zip = new File(['PK'], 'ผลึก cells.zip');

  it('posts the zip itself as the body with its name, project and dataset name', () => {
    void uploadImagesZip(zip, { projectId: 4, name: 'Cells 1' });

    const xhr = FakeXHR.last;
    expect(xhr.method).toBe('POST');
    const url = new URL(xhr.url, 'http://x');
    expect(url.pathname).toBe('/api/datasets/upload-images');
    expect(url.searchParams.get('filename')).toBe('ผลึก cells.zip');
    expect(url.searchParams.get('project_id')).toBe('4');
    expect(url.searchParams.get('name')).toBe('Cells 1');
    expect(xhr.body).toBe(zip);
    expect(xhr.headers['Content-Type']).toBe('application/zip');
  });

  it('leaves the name out when none is given', () => {
    void uploadImagesZip(zip, { projectId: 4 });

    expect(new URL(FakeXHR.last.url, 'http://x').searchParams.has('name')).toBe(false);
  });

  it('reports progress and resolves with the ids', async () => {
    const seen: [number, number][] = [];
    const promise = uploadImagesZip(zip, { projectId: 4, onProgress: (l, t) => seen.push([l, t]) });

    FakeXHR.last.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 2 });
    FakeXHR.last.respond(202, { dataset_id: 1, version_id: 2, job_id: 3 });

    expect(seen).toEqual([[1, 2]]);
    await expect(promise).resolves.toEqual({ dataset_id: 1, version_id: 2, job_id: 3 });
  });

  it('turns an error response into an ApiError with its code and params', async () => {
    const promise = uploadImagesZip(zip, { projectId: 4 });

    FakeXHR.last.respond(422, { code: 'image.class_too_small', params: { label: 'cat' } });

    await expect(promise).rejects.toMatchObject({
      status: 422,
      code: 'image.class_too_small',
      params: { label: 'cat' }
    });
  });

  it('aborts when the signal fires', async () => {
    const controller = new AbortController();
    const promise = uploadImagesZip(zip, { projectId: 4, signal: controller.signal });

    controller.abort();

    expect(isAbort(await promise.catch((e: unknown) => e))).toBe(true);
  });
});

describe('image folders', () => {
  const stubFetch = (status: number, body: unknown) => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: status >= 200 && status < 300,
      status,
      json: async () => body
    });
    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  };

  it('lists the folders the user may import from', async () => {
    const fetchMock = stubFetch(200, [{ root: 1, path: 'cells' }]);

    await expect(listImageFolders()).resolves.toEqual([{ root: 1, path: 'cells' }]);
    expect(fetchMock).toHaveBeenCalledWith('/api/files/folders', undefined);
  });

  it('maps a 403 to an ApiError with auth.forbidden', async () => {
    stubFetch(403, { code: 'auth.forbidden' });

    const error = await listImageFolders().catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 403, code: 'auth.forbidden' });
  });

  it('sends the import as JSON with snake_case names', async () => {
    const fetchMock = stubFetch(202, { dataset_id: 1, version_id: 2, job_id: 3 });

    await importImageFolder({ projectId: 4, name: 'Cells', root: 2, path: 'a/b' });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/datasets/import-images');
    expect(init.method).toBe('POST');
    expect(init.headers['Content-Type']).toBe('application/json');
    expect(JSON.parse(init.body)).toEqual({ project_id: 4, name: 'Cells', root: 2, path: 'a/b' });
  });

  it('maps an import error to its code and params', async () => {
    stubFetch(422, { code: 'image.no_images', params: {} });

    await expect(
      importImageFolder({ projectId: 4, name: 'x', root: 2, path: 'a' })
    ).rejects.toMatchObject({ status: 422, code: 'image.no_images' });
  });
});

describe('image helpers', () => {
  it('reads a missing dataset kind as table', () => {
    expect(datasetKind({})).toBe('table');
    expect(datasetKind({ kind: 'image' })).toBe('image');
  });

  it('recognises an image profile', () => {
    expect(isImageProfile({ kind: 'image', images: 3 })).toBe(true);
    expect(isImageProfile({ rows: 3, columns: [] })).toBe(false);
    expect(isImageProfile(null)).toBe(false);
  });

  it('recognises zip names', () => {
    expect(isZipName('a.ZIP')).toBe(true);
    expect(isZipName('a.zip.txt')).toBe(false);
  });

  it('builds a picture address with an encoded path', () => {
    expect(imageUrl(1, 2, 'a/b c.png', 'thumb')).toBe(
      '/api/datasets/1/versions/2/image?path=a%2Fb%20c.png&size=thumb'
    );
  });
});
