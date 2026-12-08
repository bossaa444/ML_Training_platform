import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jobs, refreshSummary, startSummaryPolling } from './jobs.svelte';

const api = vi.hoisted(() => ({ getSummary: vi.fn() }));
vi.mock('#lib/api/jobs.js', () => api);

const summary = (running: number, queued = 0) => ({
  queued,
  running,
  succeeded: 0,
  failed: 0,
  cancelled: 0
});

beforeEach(() => {
  vi.useFakeTimers();
  api.getSummary.mockReset();
  jobs.running = 0;
  jobs.queued = 0;
  jobs.reachable = true;
  Object.defineProperty(document, 'hidden', { value: false, configurable: true });
});

afterEach(() => vi.useRealTimers());

describe('job counter', () => {
  it('stores the running and queued counts', async () => {
    api.getSummary.mockResolvedValue(summary(2, 3));

    await refreshSummary();

    expect(jobs).toMatchObject({ running: 2, queued: 3, reachable: true });
  });

  it('keeps the last counts and flags the server as unreachable on failure', async () => {
    api.getSummary.mockResolvedValueOnce(summary(2));
    await refreshSummary();
    api.getSummary.mockRejectedValueOnce(new Error('down'));

    await refreshSummary();

    expect(jobs.running).toBe(2);
    expect(jobs.reachable).toBe(false);
  });

  it('polls on an interval and stops when told to', async () => {
    api.getSummary.mockResolvedValue(summary(1));

    const stop = startSummaryPolling();
    expect(api.getSummary).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(5000);
    expect(api.getSummary).toHaveBeenCalledTimes(2);
    stop();
    await vi.advanceTimersByTimeAsync(20000);

    expect(api.getSummary).toHaveBeenCalledTimes(2);
  });

  it('pauses while the page is hidden and resumes when it is shown again', async () => {
    api.getSummary.mockResolvedValue(summary(1));
    const stop = startSummaryPolling();
    api.getSummary.mockClear();

    Object.defineProperty(document, 'hidden', { value: true, configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));
    await vi.advanceTimersByTimeAsync(20000);
    expect(api.getSummary).not.toHaveBeenCalled();

    Object.defineProperty(document, 'hidden', { value: false, configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));
    expect(api.getSummary).toHaveBeenCalledTimes(1);
    stop();
  });
});
