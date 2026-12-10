import {
  getAuthStatus,
  login as apiLogin,
  logout as apiLogout,
  setupFirstAccount,
  type User
} from '#lib/api/auth.js';
import { setLoginRequiredHandler } from '#lib/api/client.js';

/**
 * What the page knows about the login.
 * - `loading`: not asked yet
 * - `error`: the server could not be reached
 * - `open`: the server does not ask for a login
 * - `setup`: no account exists yet, so the first one is made
 * - `login`: an account is needed
 * - `in`: logged in
 */
export type AuthPhase = 'loading' | 'error' | 'open' | 'setup' | 'login' | 'in';

export const auth = $state<{ phase: AuthPhase; user: User | null }>({
  phase: 'loading',
  user: null
});

export async function refreshAuth(): Promise<void> {
  try {
    const status = await getAuthStatus();
    auth.user = status.user;
    auth.phase = !status.enabled
      ? 'open'
      : status.user
        ? 'in'
        : status.setup_required
          ? 'setup'
          : 'login';
  } catch {
    auth.phase = 'error';
  }
}

/** The server said the login ended (a day passed, or the password was changed elsewhere). */
export function markLoggedOut() {
  if (auth.phase === 'in') {
    auth.phase = 'login';
    auth.user = null;
  }
}

export function watchLogin() {
  setLoginRequiredHandler(markLoggedOut);
  return () => setLoginRequiredHandler(null);
}

export async function logIn(username: string, password: string): Promise<void> {
  auth.user = await apiLogin(username, password);
  auth.phase = 'in';
}

export async function createFirstAccount(username: string, password: string): Promise<void> {
  auth.user = await setupFirstAccount(username, password);
  auth.phase = 'in';
}

export async function logOut(): Promise<void> {
  await apiLogout().catch(() => {});
  auth.user = null;
  auth.phase = 'login';
}
