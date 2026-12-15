import { request } from './client';
import type { Task } from './training';

export interface ModelFeature {
  name: string;
  role: 'numeric' | 'categorical' | 'datetime';
}

export interface ServedModel {
  run_id: number;
  /** The server defaults it to 	able. */
  kind?: 'table' | 'image';
  model_id: string;
  task: Task;
  target: string;
  features: ModelFeature[];
  classes: string[] | null;
  bytes: number;
  sha256: string;
  /** Image models: the side length (pixels) pictures are resized to. */
  img_size?: number | null;
}

export type OutputFormat = 'csv' | 'parquet';

export const getModel = (runId: number) => request<ServedModel>(`/api/models/${runId}`);

export const startBatchPredict = (
  runId: number,
  body: { dataset_id: number; version?: number; format: OutputFormat; probabilities?: boolean }
) =>
  request<{ job_id: number; dataset_id: number; version: number }>(
    `/api/models/${runId}/predict-batch`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }
  );

export const modelDownloadPath = (runId: number) => `/api/models/${runId}/download`;
export const predictionDownloadPath = (jobId: number) => `/api/predictions/${jobId}/download`;

// ---- image models ---------------------------------------------------------------------------

export interface ImagePrediction {
  top: { label: string; probability: number }[];
  classes: number;
  model: { run_id: number; model_id: string };
}

/** Classify one picture. The file is sent as the raw body, not as a form. */
export const predictImage = (runId: number, file: Blob, topK = 3, signal?: AbortSignal) =>
  request<ImagePrediction>(`/api/models/${runId}/predict-image?top_k=${topK}`, {
    method: 'POST',
    headers: { 'Content-Type': file.type.startsWith('image/') ? file.type : 'image/jpeg' },
    body: file,
    signal
  });

/** Classify every picture of an image dataset as a background job. */
export const startImagePrediction = (
  runId: number,
  body: { dataset_id: number; version?: number; format: OutputFormat }
) => startBatchPredict(runId, body);
