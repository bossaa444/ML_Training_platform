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

export type DatasetKind = 'table' | 'image';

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
  /** The server defaults it to `table`; use `datasetKind()` to read it. */
  kind?: DatasetKind;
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
  kind?: DatasetKind;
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

export interface ProfileState<P = Profile> {
  status: 'none' | 'processing' | 'ready' | 'failed';
  progress: number;
  error_code: string | null;
  job_id: number | null;
  profile: P | null;
}

export const getProfile = (id: number, version: number) =>
  request<ProfileState>(`/api/datasets/${id}/versions/${version}/profile`);

// ---- images ---------------------------------------------------------------------------------

export const datasetKind = (dataset: { kind?: DatasetKind }): DatasetKind =>
  dataset.kind ?? 'table';

export interface SizeStats {
  min: number;
  max: number;
  mean: number;
  median: number;
}

export interface ImageClassCount {
  label: string;
  count: number;
}

export interface ImageProfile {
  kind: 'image';
  images: number;
  /** False for a flat folder of pictures: usable for prediction only. */
  labeled: boolean;
  classes: ImageClassCount[];
  width: SizeStats;
  height: SizeStats;
  /** Picture count per format, such as `{ jpeg: 40, png: 2 }`. */
  formats: Record<string, number>;
  /** Pictures left out, per reason (`corrupt`, `too_large`, ...). */
  skipped: Record<string, number>;
}

export const isImageProfile = (value: unknown): value is ImageProfile =>
  typeof value === 'object' && value !== null && (value as { kind?: unknown }).kind === 'image';

/** The profile of an image dataset. The profile is `ImageProfile` once `status` is `ready`. */
export const getImageProfile = (id: number, version: number) =>
  request<ProfileState<ImageProfile>>(`/api/datasets/${id}/versions/${version}/profile`);

export interface ImageFolder {
  root: number;
  path: string;
}

/** Server folders the user may import pictures from. 403 `auth.forbidden` if there are none. */
export const listImageFolders = () => request<ImageFolder[]>('/api/files/folders');

export const importImageFolder = (body: {
  projectId: number;
  name: string;
  root: number;
  path: string;
}) =>
  request<UploadResult>('/api/datasets/import-images', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      project_id: body.projectId,
      name: body.name,
      root: body.root,
      path: body.path
    })
  });

export type ImageSize = 'thumb' | 'full';

/** The address of one picture, for `<img src>`. `path` is relative to the dataset. */
export const imageUrl = (
  datasetId: number,
  version: number,
  path: string,
  size: ImageSize = 'thumb'
) =>
  `/api/datasets/${datasetId}/versions/${version}/image?path=${encodeURIComponent(path)}&size=${size}`;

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
  const query = new URLSearchParams({
    filename: file.name,
    encoding: options.encoding ?? 'auto',
    project_id: String(options.projectId)
  });
  return sendFile(`/api/datasets/upload?${query}`, 'text/csv', file, options);
}

export interface ImageUploadOptions {
  projectId: number;
  /** The dataset name. The server derives one from the file name when it is left out. */
  name?: string;
  onProgress?: (loaded: number, total: number) => void;
  signal?: AbortSignal;
}

export const isZipName = (name: string) => name.toLowerCase().endsWith('.zip');

/** Send a zip of class folders (`class_name/picture.jpg`) as the raw body, with progress. */
export function uploadImagesZip(file: File, options: ImageUploadOptions): Promise<UploadResult> {
  const query = new URLSearchParams({
    filename: file.name,
    project_id: String(options.projectId)
  });
  if (options.name) query.set('name', options.name);
  return sendFile(`/api/datasets/upload-images?${query}`, 'application/zip', file, options);
}

function sendFile(
  url: string,
  contentType: string,
  file: File,
  options: Pick<ImageUploadOptions, 'onProgress' | 'signal'>
): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const { signal } = options;
    if (signal?.aborted) {
      reject(new DOMException('Upload cancelled', 'AbortError'));
      return;
    }

    const xhr = new XMLHttpRequest();
    xhr.open('POST', url);
    xhr.setRequestHeader('Content-Type', contentType);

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
