export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface Job {
  id: number;
  type: string;
  status: JobStatus;
  progress: number;
  stage: string | null;
  log: string;
  error_code: string | null;
  error_detail: string | null;
  result: Record<string, unknown> | null;
  cancel_requested: boolean;
  created_by: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  updated_at: string;
  version: number;
}

export interface JobSummary {
  queued: number;
  running: number;
  succeeded: number;
  failed: number;
  cancelled: number;
}

export const ACTIVE: readonly JobStatus[] = ['queued', 'running'];

/** An error from the API: a code the interface translates, never a sentence. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly params: Record<string, unknown> = {}
  ) {
    super(code);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, 'api.unreachable');
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      code?: string;
      params?: Record<string, unknown>;
    } | null;
    throw new ApiError(response.status, body?.code ?? 'api.error', body?.params ?? {});
  }
  return (await response.json()) as T;
}

export function listJobs(options: { status?: JobStatus[]; limit?: number } = {}) {
  const query = new URLSearchParams();
  for (const s of options.status ?? []) query.append('status', s);
  if (options.limit) query.set('limit', String(options.limit));
  const suffix = query.size ? `?${query}` : '';
  return request<{ items: Job[]; total: number }>(`/api/jobs${suffix}`);
}

export const getSummary = () => request<JobSummary>('/api/jobs/summary');

export const createJob = (type: string, params: Record<string, unknown> = {}) =>
  request<Job>('/api/jobs', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ type, params })
  });

export const cancelJob = (id: number) => request<Job>(`/api/jobs/${id}/cancel`, { method: 'POST' });

/**
 * Follow one job live. Calls `onJob` for each change and `onEnd` once it has finished.
 * EventSource reconnects by itself after a network drop; the server resends the current
 * state, so nothing is lost. Returns a function that closes the stream.
 */
export function followJob(id: number, onJob: (job: Job) => void, onEnd?: () => void): () => void {
  const source = new EventSource(`/api/jobs/${id}/events`);
  source.addEventListener('job', (event) => onJob(JSON.parse((event as MessageEvent).data) as Job));
  source.addEventListener('end', () => {
    source.close();
    onEnd?.();
  });
  return () => source.close();
}
