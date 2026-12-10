import { request } from './client';
import type { Task } from './training';

export interface ModelFeature {
  name: string;
  role: 'numeric' | 'categorical' | 'datetime';
}

export interface ServedModel {
  run_id: number;
  model_id: string;
  task: Task;
  target: string;
  features: ModelFeature[];
  classes: string[] | null;
  bytes: number;
  sha256: string;
}

export type OutputFormat = 'csv' | 'parquet';

export const getModel = (runId: number) => request<ServedModel>(`/api/models/${runId}`);

export const startBatchPredict = (
  runId: number,
  body: { dataset_id: number; version?: number; format: OutputFormat; probabilities: boolean }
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
