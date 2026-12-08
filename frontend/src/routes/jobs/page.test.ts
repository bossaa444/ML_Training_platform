import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, type Job } from '#lib/api/jobs.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

const api = vi.hoisted(() => ({
  listJobs: vi.fn(),
  createJob: vi.fn(),
  cancelJob: vi.fn(),
  followJob: vi.fn(() => () => {}),
  getSummary: vi.fn()
}));

vi.mock('#lib/api/jobs.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/jobs.js')>()),
  ...api
}));

function job(overrides: Partial<Job> = {}): Job {
  return {
    id: 5,
    type: 'sleep',
    status: 'running',
    progress: 0.4,
    stage: '4/10',
    log: 'started\nstep 1 done\n',
    error_code: null,
    error_detail: null,
    result: null,
    cancel_requested: false,
    created_by: null,
    created_at: '2026-12-09T10:00:00Z',
    started_at: '2026-12-09T10:00:01Z',
    finished_at: null,
    updated_at: '2026-12-09T10:00:05Z',
    version: 3,
    ...overrides
  };
}

const list = (items: Job[]) => api.listJobs.mockResolvedValue({ items, total: items.length });

beforeEach(() => {
  // reset (not just clear) so a value set by one test cannot leak into the next
  vi.resetAllMocks();
  api.followJob.mockReturnValue(() => {});
  api.getSummary.mockResolvedValue({
    queued: 0,
    running: 0,
    succeeded: 0,
    failed: 0,
    cancelled: 0
  });
  setLocale('en');
});

describe('Jobs page', () => {
  it('shows an empty state when there are no jobs', async () => {
    list([]);
    render(Page);

    expect(await screen.findByText('No jobs in the queue')).toBeInTheDocument();
  });

  it('lists each job with its number, status word and progress', async () => {
    list([
      job(),
      job({ id: 4, status: 'succeeded', progress: 1, finished_at: '2026-12-09T10:00:30Z' })
    ]);
    render(Page);

    expect(await screen.findByText('JOB-005')).toBeInTheDocument();
    expect(screen.getByText('JOB-004')).toBeInTheDocument();
    expect(screen.getByText('Running')).toBeInTheDocument();
    expect(screen.getByText('Done')).toBeInTheDocument();
    expect(screen.getByRole('progressbar', { name: /JOB-5/ })).toHaveAttribute(
      'aria-valuenow',
      '40'
    );
  });

  it('offers cancel only for jobs that are still active', async () => {
    list([job(), job({ id: 4, status: 'failed', error_code: 'job.failed' })]);
    render(Page);

    await screen.findByText('JOB-005');
    expect(screen.getAllByRole('button', { name: 'Cancel' })).toHaveLength(1);
  });

  it('cancels a job and reloads the list', async () => {
    list([job()]);
    api.cancelJob.mockResolvedValue(job({ cancel_requested: true }));
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));

    await waitFor(() => expect(api.cancelJob).toHaveBeenCalledWith(5));
    await waitFor(() => expect(api.listJobs.mock.calls.length).toBeGreaterThan(1));
  });

  it('shows no progress bar for a job that never started, even a cancelled one', async () => {
    list([
      job({ id: 3, status: 'cancelled', progress: 0, started_at: null }),
      job({ id: 2, status: 'queued', progress: 0, started_at: null })
    ]);
    render(Page);

    await screen.findByText('JOB-003');
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
  });

  it('still shows the part-way progress of a job cancelled while running', async () => {
    list([
      job({ id: 3, status: 'cancelled', progress: 0.33, finished_at: '2026-12-09T10:00:09Z' })
    ]);
    render(Page);

    expect(await screen.findByRole('progressbar')).toHaveAttribute('aria-valuenow', '33');
  });

  it('shows "Cancelling…" and no second cancel button once a stop was requested', async () => {
    list([job({ cancel_requested: true })]);
    render(Page);

    expect(await screen.findAllByText('Cancelling…')).not.toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled();
  });

  it('shows the details and log of the selected job and follows it live', async () => {
    list([job()]);
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: /JOB-005/ }));

    expect(await screen.findByText(/step 1 done/)).toBeInTheDocument();
    expect(screen.getByText('4/10')).toBeInTheDocument();
    expect(screen.getByText('Updating live')).toBeInTheDocument();
    expect(api.followJob).toHaveBeenCalledWith(5, expect.any(Function), expect.any(Function));
  });

  it('does not follow a job that has already finished', async () => {
    list([job({ status: 'succeeded', progress: 1, finished_at: '2026-12-09T10:00:30Z' })]);
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: /JOB-005/ }));

    expect(api.followJob).not.toHaveBeenCalled();
  });

  it('translates a failed job’s error code into the user’s language', async () => {
    list([job({ status: 'failed', error_code: 'job.worker_restarted' })]);
    setLocale('th');
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: /JOB-005/ }));

    expect(await screen.findByText('worker รีสตาร์ทระหว่างที่งานนี้กำลังรัน')).toBeInTheDocument();
  });

  it('starts a test job, selects it and refreshes', async () => {
    const created = job({ id: 9, status: 'queued', progress: 0, started_at: null });
    api.listJobs.mockResolvedValueOnce({ items: [], total: 0 });
    api.createJob.mockResolvedValue(created);
    render(Page);
    await screen.findByText('No jobs in the queue');
    api.listJobs.mockResolvedValue({ items: [created], total: 1 });

    await fireEvent.click(screen.getByRole('button', { name: 'Run a test job' }));

    await waitFor(() => expect(api.createJob).toHaveBeenCalledWith('sleep', expect.any(Object)));
    // The new job appears in the table and is selected, so its details show beside it too.
    expect(await screen.findAllByText('JOB-009')).toHaveLength(2);
    expect(screen.getByRole('complementary', { name: 'Job details' })).toBeInTheDocument();
    expect(screen.getAllByText('Waiting').length).toBeGreaterThan(0);
  });

  it('reports a failed action in the user’s language and keeps the page usable', async () => {
    list([job()]);
    api.cancelJob.mockRejectedValue(new ApiError(409, 'job.not_cancellable'));
    render(Page);

    await fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));

    expect(await screen.findByText('This job has already finished.')).toBeInTheDocument();
    expect(screen.getByText('JOB-005')).toBeInTheDocument();
  });

  it('shows a retry when the list cannot be loaded', async () => {
    api.listJobs.mockRejectedValue(new ApiError(0, 'api.unreachable'));
    render(Page);

    expect(await screen.findByText('Could not load jobs.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });
});
