/**
 * Placeholder for the job queue. Task 4 replaces this with a live feed from the backend;
 * until then nothing runs, and the interface says so honestly.
 */
export const jobs = $state<{ running: number }>({ running: 0 });
