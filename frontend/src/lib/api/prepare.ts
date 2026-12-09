import type { Column, RowFilter } from './datasets';
import { request } from './client';

export type CastTo = 'integer' | 'float' | 'text' | 'date' | 'timestamp' | 'boolean';
export type FillMethod = 'value' | 'mean' | 'median' | 'previous';

export type Step =
  | { op: 'drop_columns'; columns: string[] }
  | { op: 'cast'; column: string; to: CastTo }
  | { op: 'fill_missing'; column: string; method: FillMethod; value?: string | null }
  | { op: 'filter'; conditions: RowFilter[] }
  | { op: 'dedupe'; columns: string[] }
  | { op: 'formula'; name: string; expression: string };

export type StepOp = Step['op'];

export const STEP_OPS: StepOp[] = [
  'drop_columns',
  'cast',
  'fill_missing',
  'filter',
  'dedupe',
  'formula'
];
export const CAST_TYPES: CastTo[] = ['integer', 'float', 'text', 'date', 'timestamp', 'boolean'];
export const FILL_METHODS: FillMethod[] = ['value', 'mean', 'median', 'previous'];

export interface Recipe {
  steps: Step[];
}

/** Why a step cannot run. `step` is its position (0-based) or null if no step is to blame. */
export interface StepProblem {
  step: number | null;
  reason: string;
  detail: string;
}

export interface Preview {
  /** The columns going into each step, then the columns of the final table. */
  schemas: Column[][];
  problem: StepProblem | null;
  /** How many steps the rows below include. */
  shown_after: number;
  columns: Column[];
  rows: unknown[][];
  total: number | null;
}

export interface SavedVersion {
  dataset_id: number;
  version_id: number;
  version: number;
  job_id: number;
}

export interface SavedRecipe {
  dataset_id: number;
  dataset_name: string;
  version: number;
  recipe: Recipe;
  created_at: string;
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body)
});

export const previewRecipe = (id: number, version: number, recipe: Recipe, upto: number) =>
  request<Preview>(
    `/api/datasets/${id}/versions/${version}/prepare/preview`,
    json({ recipe, upto })
  );

export const saveRecipe = (id: number, version: number, recipe: Recipe) =>
  request<SavedVersion>(`/api/datasets/${id}/versions/${version}/prepare`, json({ recipe }));

export const listRecipes = () => request<SavedRecipe[]>('/api/datasets/recipes');
