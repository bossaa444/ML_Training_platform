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

export const listDatasets = (limit = 50, offset = 0) =>
  request<{ items: Dataset[]; total: number }>(`/api/datasets?limit=${limit}&offset=${offset}`);

export interface UploadOptions {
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
export function uploadCsv(file: File, options: UploadOptions = {}): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const { signal } = options;
    if (signal?.aborted) {
      reject(new DOMException('Upload cancelled', 'AbortError'));
      return;
    }

    const xhr = new XMLHttpRequest();
    const query = new URLSearchParams({
      filename: file.name,
      encoding: options.encoding ?? 'auto'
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
