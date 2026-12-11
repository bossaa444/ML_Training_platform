import { request } from './client';

export type GlobalRole = 'admin' | 'member';

export interface User {
  id: number;
  username: string;
  /** Left out when the server lists users to a non-admin (only id, username, disabled). */
  role?: GlobalRole;
  disabled?: boolean;
  created_at: string | null;
  last_login_at: string | null;
}

export interface AuthStatus {
  enabled: boolean;
  setup_required: boolean;
  user: User | null;
}

const post = (body?: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body)
});

export const getAuthStatus = () => request<AuthStatus>('/api/auth/status');
export const setupFirstAccount = (username: string, password: string) =>
  request<User>('/api/auth/setup', post({ username, password }));
export const login = (username: string, password: string) =>
  request<User>('/api/auth/login', post({ username, password }));
export const logout = () => request<void>('/api/auth/logout', post());
export const changePassword = (current: string, next: string) =>
  request<void>('/api/auth/password', post({ current, new: next }));
export const listUsers = () => request<User[]>('/api/users');
export const createUser = (username: string, password: string, role?: GlobalRole) =>
  request<User>('/api/users', post(role ? { username, password, role } : { username, password }));
export const updateUser = (id: number, changes: { role?: GlobalRole; disabled?: boolean }) =>
  request<User>(`/api/users/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(changes)
  });

export interface Stats {
  version: string;
  cpu: { percent: number; cores: number };
  memory: { total_bytes: number; used_bytes: number; percent: number };
  disk: {
    total_bytes: number;
    used_bytes: number;
    free_bytes: number;
    kept_bytes: Record<string, number>;
    database_bytes: number;
  };
  gpus: {
    name: string;
    memory_mb: number;
    memory_used_mb: number | null;
    utilization_percent: number | null;
  }[];
  queue: Record<string, number>;
}

export const getStats = () => request<Stats>('/api/system/stats');
