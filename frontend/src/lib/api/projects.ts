import { request } from './client';

export type ProjectRole = 'owner' | 'editor' | 'viewer';

export interface Project {
  id: number;
  name: string;
  /** The signed-in user's role in the project. */
  role: ProjectRole;
  created_at: string;
}

export interface Member {
  user_id: number;
  username: string;
  role: ProjectRole;
  disabled: boolean;
}

const send = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body)
});

export const listProjects = () => request<Project[]>('/api/projects');
export const createProject = (name: string) =>
  request<Project>('/api/projects', send('POST', { name }));
export const getProject = (id: number) => request<Project>(`/api/projects/${id}`);
export const renameProject = (id: number, name: string) =>
  request<Project>(`/api/projects/${id}`, send('PATCH', { name }));
export const deleteProject = (id: number) =>
  request<void>(`/api/projects/${id}`, { method: 'DELETE' });

export const listMembers = (id: number) => request<Member[]>(`/api/projects/${id}/members`);
export const addMember = (id: number, userId: number, role: ProjectRole) =>
  request<Member>(`/api/projects/${id}/members`, send('POST', { user_id: userId, role }));
export const setMemberRole = (id: number, userId: number, role: ProjectRole) =>
  request<Member>(`/api/projects/${id}/members/${userId}`, send('PATCH', { role }));
export const removeMember = (id: number, userId: number) =>
  request<void>(`/api/projects/${id}/members/${userId}`, { method: 'DELETE' });
