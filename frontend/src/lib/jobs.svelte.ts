import { getSummary } from '#lib/api/jobs.js';
import { projects } from '#lib/projects.svelte.js';

/** How many jobs are queued or running. Shown in the top bar on every page. */
export const jobs = $state<{ running: number; queued: number; reachable: boolean }>({
  running: 0,
  queued: 0,
  reachable: true
});

const INTERVAL_MS = 5000;

export async function refreshSummary(): Promise<void> {
  try {
    const summary = await getSummary(projects.current);
    jobs.running = summary.running;
    jobs.queued = summary.queued;
    jobs.reachable = true;
  } catch {
    jobs.reachable = false;
  }
}

/** Poll while the page is visible. Returns a function that stops it. */
export function startSummaryPolling(): () => void {
  let timer: ReturnType<typeof setInterval> | undefined;

  const start = () => {
    void refreshSummary();
    timer ??= setInterval(() => void refreshSummary(), INTERVAL_MS);
  };
  const stop = () => {
    if (timer) clearInterval(timer);
    timer = undefined;
  };
  const onVisibility = () => (document.hidden ? stop() : start());

  document.addEventListener('visibilitychange', onVisibility);
  if (!document.hidden) start();

  return () => {
    stop();
    document.removeEventListener('visibilitychange', onVisibility);
  };
}
