import { ApiError, request } from './client';

export type VersionStatus = 'processing' | 'ready' | 'failed' | 'cancelled';

export interface Column {
  name: string;
  type: string;
}

export interface JobBrief {
  id: number;
  status: string;
  progress: number;
  stage: string | null;
}

export interface Version {
  id: number;
  dataset_id: number;
  version: number;
  status: VersionStatus;
  original_filename: string;
  source_bytes: number;
  encoding: string | null;
  rows: number | null;
  columns: Column[] | null;
  size_bytes: number | null;
  types_inferred: boolean | null;
  warnings: string[];
  /** The version this one was made from, if it came from a recipe. */
  source_version: number | null;
  recipe: { steps: unknown[] } | null;
  error_code: string | null;
  error_detail: string | null;
  created_at: string;
  ready_at: string | null;
  job: JobBrief | null;
}

export interface Dataset {
  id: number;
  name: string;
  created_by: string | null;
  created_at: string;
  latest: Version | null;
}

export interface UploadResult {
  dataset_id: number;
  version_id: number;
  job_id: number;
}

/** What the upload form offers. `auto` lets the server detect it. */
export const ENCODINGS = ['auto', 'utf-8', 'cp874', 'gb18030', 'latin-1', 'utf-16'] as const;
export type EncodingChoice = (typeof ENCODINGS)[number];

export interface DatasetDetail {
  id: number;
  name: string;
  created_by: string | null;
  created_at: string;
  versions: Version[];
}

export const getDataset = (id: number) => request<DatasetDetail>(`/api/datasets/${id}`);

export const deleteDataset = (id: number) =>
  request<void>(`/api/datasets/${id}`, { method: 'DELETE' });

// ---- reading rows ---------------------------------------------------------------------------

export type FilterOp =
  'eq' | 'ne' | 'gt' | 'ge' | 'lt' | 'le' | 'contains' | 'is_null' | 'not_null';

export interface RowFilter {
  column: string;
  op: FilterOp;
  value?: string;
}

export interface RowsQuery {
  offset: number;
  limit: number;
  sort?: string | null;
  desc?: boolean;
  filters?: RowFilter[];
  signal?: AbortSignal;
}

export interface RowsPage {
  columns: string[];
  rows: unknown[][];
  total: number;
}

export function getRows(id: number, version: number, query: RowsQuery): Promise<RowsPage> {
  const params = new URLSearchParams({
    offset: String(query.offset),
    limit: String(query.limit)
  });
  if (query.sort) params.set('sort', query.sort);
  if (query.desc) params.set('desc', 'true');
  if (query.filters && query.filters.length > 0) {
    params.set('filters', JSON.stringify(query.filters));
  }
  return request<RowsPage>(`/api/datasets/${id}/versions/${version}/rows?${params}`, {
    signal: query.signal
  });
}

// ---- profile --------------------------------------------------------------------------------

export type ColumnKind = 'numeric' | 'text' | 'boolean' | 'temporal';

export interface Histogram {
  edges: number[];
  counts: number[];
}

export interface TopValue {
  value: string;
  count: number;
}

export interface ColumnProfile {
  name: string;
  type: string;
  kind: ColumnKind;
  count: number;
  nulls: number;
  null_ratio: number;
  distinct: number;
  min?: number | string | null;
  max?: number | string | null;
  mean?: number | null;
  std?: number | null;
  q25?: number | null;
  median?: number | null;
  q75?: number | null;
  histogram?: Histogram;
  top?: TopValue[];
}

export interface Correlation {
  columns: string[];
  matrix: (number | null)[][];
  truncated: boolean;
}

export interface Profile {
  rows: number;
  /** False when distinct counts and percentiles are estimates (very large datasets). */
  exact: boolean;
  columns: ColumnProfile[];
  correlation: Correlation | null;
}

export interface ProfileState {
  status: 'none' | 'processing' | 'ready' | 'failed';
  progress: number;
  error_code: string | null;
  job_id: number | null;
  profile: Profile | null;
}

export const getProfile = (id: number, version: number) =>
  request<ProfileState>(`/api/datasets/${id}/versions/${version}/profile`);

export const startProfile = (id: number, version: number) =>
  request<ProfileState>(`/api/datasets/${id}/versions/${version}/profile`, { method: 'POST' });

export const listDatasets = (limit = 50, offset = 0, projectId?: number | null) =>
  request<{ items: Dataset[]; total: number }>(
    `/api/datasets?limit=${limit}&offset=${offset}${projectId != null ? `&project_id=${projectId}` : ''}`
  );

export interface UploadOptions {
  /** The project the dataset goes into. The server refuses an upload without it. */
  projectId: number;
  encoding?: string;
  onProgress?: (loaded: number, total: number) => void;
  signal?: AbortSignal;
}

export const isCsvName = (name: string) => name.toLowerCase().endsWith('.csv');

export const isAbort = (error: unknown) =>
  error instanceof DOMException && error.name === 'AbortError';

/**
 * Send a CSV to the server as the raw request body. The browser streams the file from disk,
 * so a multi-gigabyte file never sits in the page's memory. XMLHttpRequest is used because
 * `fetch` cannot report upload progress.
 */
export function uploadCsv(file: File, options: UploadOptions): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const { signal } = options;
    if (signal?.aborted) {
      reject(new DOMException('Upload cancelled', 'AbortError'));
      return;
    }

    const xhr = new XMLHttpRequest();
    const query = new URLSearchParams({
      filename: file.name,
      encoding: options.encoding ?? 'auto',
      project_id: String(options.projectId)
    });
    xhr.open('POST', `/api/datasets/upload?${query}`);
    xhr.setRequestHeader('Content-Type', 'text/csv');

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) options.onProgress?.(event.loaded, event.total);
    };
    xhr.onload = () => {
      let body: { code?: string; params?: Record<string, unknown> } | UploadResult | null = null;
      try {
        body = JSON.parse(xhr.responseText) as typeof body;
      } catch {
        body = null;
      }
      if (xhr.status >= 200 && xhr.status < 300 && body) {
        resolve(body as UploadResult);
        return;
      }
      const failure = (body ?? {}) as { code?: string; params?: Record<string, unknown> };
      reject(new ApiError(xhr.status, failure.code ?? 'api.error', failure.params ?? {}));
    };
    xhr.onerror = () => reject(new ApiError(0, 'api.unreachable'));
    xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'));
    signal?.addEventListener('abort', () => xhr.abort(), { once: true });

    xhr.send(file);
  });
}
