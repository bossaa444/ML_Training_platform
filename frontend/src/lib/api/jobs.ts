import { ApiError, request } from './client';

export { ApiError };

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

export function listJobs(
  options: { status?: JobStatus[]; limit?: number; projectId?: number | null } = {}
) {
  const query = new URLSearchParams();
  if (options.projectId != null) query.set('project_id', String(options.projectId));
  for (const s of options.status ?? []) query.append('status', s);
  if (options.limit) query.set('limit', String(options.limit));
  const suffix = query.size ? `?${query}` : '';
  return request<{ items: Job[]; total: number }>(`/api/jobs${suffix}`);
}

export const getSummary = (projectId?: number | null) =>
  request<JobSummary>(`/api/jobs/summary${projectId != null ? `?project_id=${projectId}` : ''}`);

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
