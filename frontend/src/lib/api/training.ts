import { request } from './client';

export type Task = 'classification' | 'regression';
export type Goal = 'balanced' | 'accuracy' | 'speed' | 'interpretability';
export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface ParamSpec {
  name: string;
  kind: 'int' | 'float' | 'choice' | 'int_list';
  default: unknown;
  min: number | null;
  max: number | null;
  choices: string[];
  min_items: number | null;
  max_items: number | null;
}

export interface ModelInfo {
  id: string;
  tasks: Task[];
  complexity: number;
  gpu: boolean;
  note: string;
  params: Partial<Record<Task, ParamSpec[]>>;
  defaults: Partial<Record<Task, Record<string, unknown>>>;
}

export interface TrainingSystem {
  gpus: { name: string; memory_mb: number; driver: string }[];
  gpu_mode: string;
  cpu_count: number;
  memory_budget_mb: number;
  libraries: Record<string, string>;
}

export interface TaskSuggestion {
  task: Task;
  reason: string;
  distinct: number;
  rows: number;
  column_type: string;
}

export interface RunRequest {
  dataset_id: number;
  version?: number;
  target: string;
  model: string;
  task?: Task;
  features?: string[];
  params?: Record<string, unknown>;
  test_size?: number;
  seed?: number;
  use_gpu?: boolean;
}

export interface RunCreated {
  run_id: number;
  experiment_id: number;
  job_id: number;
  task: Task;
  task_guessed: boolean;
}

export interface JobBrief {
  id: number;
  status: string;
  progress: number;
  stage: string | null;
}

export interface Run {
  id: number;
  experiment_id: number;
  dataset_id: number;
  dataset_version: number;
  status: RunStatus;
  model_id: string;
  task: Task;
  task_guessed: boolean;
  target: string;
  features: string[];
  params: Record<string, unknown>;
  test_size: number;
  seed: number;
  use_gpu: boolean;
  created_by?: string | null;
  metrics: Record<string, number> | null;
  data_info: DataInfo | null;
  model_info: ModelDetails | null;
  error_code: string | null;
  error_params: Record<string, unknown>;
  error_detail: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  job: JobBrief | null;
}

export interface DataInfo {
  rows_total: number;
  rows_usable: number;
  rows_without_target: number;
  rows_used: number;
  rows_train: number;
  rows_test: number;
  sampled: boolean;
  sample_fraction: number | null;
  sample_method: string | null;
  stratified_split: boolean | null;
  classes: string[] | null;
  features_used: string[];
  features_dropped: { name: string; reason: string }[];
  timings: Record<string, number>;
}

export interface ModelDetails {
  id: string;
  params: Record<string, unknown>;
  device: string;
  gpu_fallback: boolean;
  bytes: number;
  versions: Record<string, string>;
}

export interface RocCurve {
  label: string;
  fpr: number[];
  tpr: number[];
  auc: number | null;
}

export interface Report {
  confusion_matrix?: { labels: string[]; matrix: number[][] };
  per_class?: {
    label: string;
    precision: number;
    recall: number;
    f1: number;
    support: number;
  }[];
  roc?: { curves: RocCurve[] };
  residuals?: {
    actual: number[];
    predicted: number[];
    histogram: { edges: number[]; counts: number[] };
    mean: number;
    std: number;
  };
  importance?: {
    method: 'model' | 'permutation';
    items: { feature: string; importance: number }[];
  };
}

export interface RunDetail extends Run {
  report: Report | null;
}

export interface Experiment {
  id: number;
  name: string;
  dataset_id: number;
  target: string;
  created_by: string | null;
  created_at: string;
  run_count: number | null;
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body)
});

export const listModels = (task?: Task) =>
  request<ModelInfo[]>(`/api/training/models${task ? `?task=${task}` : ''}`);

export const getTrainingSystem = () => request<TrainingSystem>('/api/training/system');

export const recommendModels = (body: {
  rows: number;
  has_categorical: boolean;
  goal: Goal;
  skill_level: 'beginner' | 'intermediate' | 'expert';
  task: Task;
}) =>
  request<{ models: string[]; data_size: 'small' | 'medium' | 'large' }>(
    '/api/training/recommend',
    json(body)
  );

export const suggestTask = (dataset_id: number, target: string, version?: number) =>
  request<TaskSuggestion>('/api/training/suggest-task', json({ dataset_id, target, version }));

export const createRun = (body: RunRequest) => request<RunCreated>('/api/runs', json(body));

export const getRun = (id: number) => request<RunDetail>(`/api/runs/${id}`);

export interface RunQuery {
  status?: RunStatus;
  model?: string;
  /** `created`, `model` or the name of a metric, such as `accuracy` */
  sort?: string;
  desc?: boolean;
  projectId?: number | null;
}

export function listRuns(experimentId?: number, limit = 50, query: RunQuery = {}) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (experimentId) params.set('experiment_id', String(experimentId));
  if (query.projectId != null) params.set('project_id', String(query.projectId));
  if (query.status) params.set('status', query.status);
  if (query.model) params.set('model', query.model);
  if (query.sort) params.set('sort', query.sort);
  if (query.desc !== undefined) params.set('desc', String(query.desc));
  return request<{ items: Run[]; total: number }>(`/api/runs?${params}`);
}

export const listExperiments = (limit = 50, projectId?: number | null) =>
  request<{ items: Experiment[]; total: number }>(
    `/api/experiments?limit=${limit}${projectId != null ? `&project_id=${projectId}` : ''}`
  );

export const getExperiment = (id: number) => request<Experiment>(`/api/experiments/${id}`);

export const deleteRun = (id: number) => request<void>(`/api/runs/${id}`, { method: 'DELETE' });
export const deleteExperiment = (id: number) =>
  request<void>(`/api/experiments/${id}`, { method: 'DELETE' });
