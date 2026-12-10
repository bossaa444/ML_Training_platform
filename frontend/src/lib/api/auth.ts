import { request } from './client';

export interface User {
  id: number;
  username: string;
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
export const createUser = (username: string, password: string) =>
  request<User>('/api/users', post({ username, password }));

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
