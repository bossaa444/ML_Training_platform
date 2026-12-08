import type { Job, JobStatus } from '#lib/api/jobs.js';

export const ACTIVE_STATUSES: readonly JobStatus[] = ['queued', 'running'];

export const isActive = (job: Pick<Job, 'status'>): boolean => ACTIVE_STATUSES.includes(job.status);

/** Translation key for an error code: `job.not_found` -> `error.job.not_found`. */
export const errorKey = (code: string): string => `error.${code}`;

/**
 * Seconds a job has been running (or ran for). Uses `now` for a job still in progress,
 * so a caller can pass a ticking clock. Returns null before the job has started.
 */
export function durationSeconds(
  job: Pick<Job, 'started_at' | 'finished_at'>,
  now: number
): number | null {
  if (!job.started_at) return null;
  const start = Date.parse(job.started_at);
  const end = job.finished_at ? Date.parse(job.finished_at) : now;
  return Math.max(0, Math.round((end - start) / 1000));
}

export type DurationParts =
  | { key: 'time.seconds'; params: { n: number } }
  | { key: 'time.minutes'; params: { m: number; s: number } }
  | { key: 'time.hours'; params: { h: number; m: number } };

export function durationParts(totalSeconds: number): DurationParts {
  if (totalSeconds < 60) return { key: 'time.seconds', params: { n: totalSeconds } };
  if (totalSeconds < 3600) {
    return {
      key: 'time.minutes',
      params: { m: Math.floor(totalSeconds / 60), s: totalSeconds % 60 }
    };
  }
  return {
    key: 'time.hours',
    params: { h: Math.floor(totalSeconds / 3600), m: Math.floor((totalSeconds % 3600) / 60) }
  };
}

/** Whole percent for display, never showing 100 until the job really succeeded. */
export function percent(job: Pick<Job, 'progress' | 'status'>): number {
  const value = Math.round(job.progress * 100);
  return job.status === 'succeeded' ? 100 : Math.min(99, Math.max(0, value));
}
