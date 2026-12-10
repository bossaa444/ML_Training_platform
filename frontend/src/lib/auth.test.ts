import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, request, setLoginRequiredHandler } from '#lib/api/client.js';
import { auth, markLoggedOut, refreshAuth, watchLogin } from '#lib/auth.svelte.js';
import LoginForm from '#lib/components/LoginForm.svelte';
import { setLocale } from '#lib/i18n/index.svelte.js';

const api = vi.hoisted(() => ({
  getAuthStatus: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  setupFirstAccount: vi.fn()
}));
vi.mock('#lib/api/auth.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/auth.js')>()),
  ...api
}));

const somchai = { id: 1, username: 'somchai', created_at: null, last_login_at: null };

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
  auth.phase = 'loading';
  auth.user = null;
});

describe('what the page knows about the login', () => {
  it('shows the app when logins are off', async () => {
    api.getAuthStatus.mockResolvedValue({ enabled: false, setup_required: false, user: null });

    await refreshAuth();

    expect(auth.phase).toBe('open');
  });

  it('asks for the first account when there is none, and for a login otherwise', async () => {
    api.getAuthStatus.mockResolvedValue({ enabled: true, setup_required: true, user: null });
    await refreshAuth();
    expect(auth.phase).toBe('setup');

    api.getAuthStatus.mockResolvedValue({ enabled: true, setup_required: false, user: null });
    await refreshAuth();
    expect(auth.phase).toBe('login');
  });

  it('knows who is logged in', async () => {
    api.getAuthStatus.mockResolvedValue({ enabled: true, setup_required: false, user: somchai });

    await refreshAuth();

    expect(auth.phase).toBe('in');
    expect(auth.user?.username).toBe('somchai');
  });

  it('says so when the server cannot be reached', async () => {
    api.getAuthStatus.mockRejectedValue(new ApiError(0, 'api.unreachable'));

    await refreshAuth();

    expect(auth.phase).toBe('error');
  });

  it('goes back to the login when the server says the login has ended', async () => {
    auth.phase = 'in';
    auth.user = somchai;
    const stop = watchLogin();
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response(JSON.stringify({ code: 'auth.required', params: {} }), { status: 401 })
        )
    );

    await expect(request('/api/datasets')).rejects.toMatchObject({ code: 'auth.required' });

    expect(auth.phase).toBe('login');
    expect(auth.user).toBeNull();
    stop();
    vi.unstubAllGlobals();
  });

  it('does not treat a wrong password as an ended login', async () => {
    const handler = vi.fn();
    setLoginRequiredHandler(handler);
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response(JSON.stringify({ code: 'auth.invalid_login', params: {} }), { status: 401 })
        )
    );

    await expect(request('/api/auth/login')).rejects.toMatchObject({ code: 'auth.invalid_login' });

    expect(handler).not.toHaveBeenCalled();
    setLoginRequiredHandler(null);
    vi.unstubAllGlobals();
  });

  it('only leaves the logged in state, not the others', () => {
    auth.phase = 'setup';
    markLoggedOut();
    expect(auth.phase).toBe('setup');
  });
});

describe('login form', () => {
  it('logs in with the name and password that were typed', async () => {
    api.login.mockResolvedValue(somchai);
    render(LoginForm, { mode: 'login' });

    await fireEvent.input(screen.getByLabelText('User name'), { target: { value: ' somchai ' } });
    await fireEvent.input(screen.getByLabelText('Password'), { target: { value: 'secret-pass' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Log in' }));

    await waitFor(() => expect(api.login).toHaveBeenCalledWith('somchai', 'secret-pass'));
    expect(auth.phase).toBe('in');
  });

  it('explains a wrong password and clears the field', async () => {
    api.login.mockRejectedValue(new ApiError(401, 'auth.invalid_login', {}));
    render(LoginForm, { mode: 'login' });
    await fireEvent.input(screen.getByLabelText('User name'), { target: { value: 'somchai' } });
    await fireEvent.input(screen.getByLabelText('Password'), { target: { value: 'nope' } });

    await fireEvent.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The user name or password is not right.'
    );
    expect(screen.getByLabelText('Password')).toHaveValue('');
    expect(auth.phase).toBe('loading');
  });

  it('says how long to wait after too many wrong passwords', async () => {
    api.login.mockRejectedValue(
      new ApiError(429, 'auth.too_many_attempts', { retry_seconds: 840 })
    );
    render(LoginForm, { mode: 'login' });
    await fireEvent.input(screen.getByLabelText('User name'), { target: { value: 'somchai' } });
    await fireEvent.input(screen.getByLabelText('Password'), { target: { value: 'nope' } });

    await fireEvent.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Try again in 840 seconds.');
  });

  it('makes the first account and logs in', async () => {
    api.setupFirstAccount.mockResolvedValue(somchai);
    render(LoginForm, { mode: 'setup' });

    expect(screen.getByRole('heading', { name: 'Create the first account' })).toBeInTheDocument();
    await fireEvent.input(screen.getByLabelText('User name'), { target: { value: 'somchai' } });
    await fireEvent.input(screen.getByLabelText(/^Password/), { target: { value: 'secret-pass' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Create the account and log in' }));

    await waitFor(() =>
      expect(api.setupFirstAccount).toHaveBeenCalledWith('somchai', 'secret-pass')
    );
    expect(auth.phase).toBe('in');
  });

  it('cannot be sent empty', () => {
    render(LoginForm, { mode: 'login' });

    expect(screen.getByRole('button', { name: 'Log in' })).toBeDisabled();
  });
});
