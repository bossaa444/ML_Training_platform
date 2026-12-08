import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, cancelJob, createJob, listJobs } from './jobs';

function respond(status: number, body: unknown) {
  return vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body
  });
}

afterEach(() => vi.unstubAllGlobals());

describe('jobs api', () => {
  it('repeats the status parameter for each status', async () => {
    const fetchMock = respond(200, { items: [], total: 0 });
    vi.stubGlobal('fetch', fetchMock);

    await listJobs({ status: ['queued', 'running'], limit: 20 });

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/jobs?status=queued&status=running&limit=20',
      undefined
    );
  });

  it('sends the job type and params as JSON', async () => {
    const fetchMock = respond(201, { id: 1 });
    vi.stubGlobal('fetch', fetchMock);

    await createJob('sleep', { seconds: 2 });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/jobs');
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body)).toEqual({ type: 'sleep', params: { seconds: 2 } });
  });

  it('turns an error response into an ApiError carrying the code', async () => {
    vi.stubGlobal('fetch', respond(409, { code: 'job.not_cancellable', params: { id: 3 } }));

    const error = await cancelJob(3).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, code: 'job.not_cancellable', params: { id: 3 } });
  });

  it('reports an unreachable server as a code, not a raw exception', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed to fetch')));

    const error = await listJobs().catch((e: unknown) => e);

    expect(error).toMatchObject({ status: 0, code: 'api.unreachable' });
  });

  it('falls back to a generic code when the error body is not JSON', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 502,
        json: async () => {
          throw new Error('not json');
        }
      })
    );

    const error = await listJobs().catch((e: unknown) => e);

    expect(error).toMatchObject({ status: 502, code: 'api.error' });
  });
});
