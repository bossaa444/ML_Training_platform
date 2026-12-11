import { request } from './client';

export type ConnectorKind = 'database' | 'rest_api' | 'server_files';
export type Dialect = 'sqlite' | 'postgresql' | 'mysql' | 'mssql';
export type PagingType = 'none' | 'page' | 'offset' | 'cursor';

export interface Connector {
  id: number;
  name: string;
  kind: ConnectorKind;
  /** What the connector reads from. Never a password or a token. */
  config: Record<string, unknown>;
  /** The names of what is kept secret, such as `password` or `header:Authorization`. */
  secret_fields: string[];
  dataset_id: number | null;
  created_at: string;
  last_fetched_at: string | null;
}

export interface ConnectorInput {
  name: string;
  kind: ConnectorKind;
  config: Record<string, unknown>;
  secret: Record<string, unknown>;
}

export interface ServerFile {
  root: number;
  path: string;
  bytes: number;
}

export interface Preview {
  columns: string[];
  rows: unknown[][];
}

const post = (body?: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body)
});

export const listConnectors = (projectId?: number | null) =>
  request<{ items: Connector[]; total: number }>(
    `/api/connectors?limit=200${projectId != null ? `&project_id=${projectId}` : ''}`
  );

/** A connector always belongs to a project, so `projectId` is required. */
export const createConnector = (body: ConnectorInput, projectId: number) =>
  request<Connector>('/api/connectors', post({ ...body, project_id: projectId }));

export const deleteConnector = (id: number) =>
  request<void>(`/api/connectors/${id}`, { method: 'DELETE' });

export const testConnector = (id: number) => request<Preview>(`/api/connectors/${id}/test`, post());

export const fetchConnector = (id: number) =>
  request<{ job_id: number; dataset_id: number; version: number }>(
    `/api/connectors/${id}/fetch`,
    post()
  );

export const listServerFiles = () => request<ServerFile[]>('/api/connectors/server-files');
