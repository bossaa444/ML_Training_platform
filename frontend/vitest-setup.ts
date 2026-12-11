import '@testing-library/jest-dom/vitest';
import { beforeEach } from 'vitest';

// Pages are only shown once the login check is done. Tests start as "logins are off", where the
// user acts as an admin and sees every control; a test that needs another user sets `auth` itself.
// Imported here, not at the top, so a test file's own vi.mock() of the API modules still applies.
beforeEach(async () => {
  const { auth } = await import('#lib/auth.svelte.js');
  auth.phase = 'open';
  auth.user = null;
});

// jsdom has no layout, so it also has no ResizeObserver (Svelte's bind:clientHeight uses one).
// Elements report a height of 0 here, which is enough for the tests that render a table.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
