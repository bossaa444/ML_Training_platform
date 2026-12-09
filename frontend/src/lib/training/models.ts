import type { Goal, RunStatus, Task } from '#lib/api/training.js';

/** The names models are known by. They are the same in every language. */
export const MODEL_NAMES: Record<string, string> = {
  logistic_regression: 'Logistic Regression',
  linear_regression: 'Linear Regression',
  ridge: 'Ridge',
  lasso: 'Lasso',
  elastic_net: 'ElasticNet',
  decision_tree: 'Decision Tree',
  random_forest: 'Random Forest',
  extra_trees: 'Extra Trees',
  gradient_boosting: 'Gradient Boosting',
  adaboost: 'AdaBoost',
  xgboost: 'XGBoost',
  lightgbm: 'LightGBM',
  catboost: 'CatBoost',
  svm: 'SVM',
  knn: 'K-Nearest Neighbors',
  naive_bayes: 'Naive Bayes',
  neural_network: 'Neural Network (MLP)'
};

export const modelName = (id: string): string => MODEL_NAMES[id] ?? id;

export const GOALS: Goal[] = ['balanced', 'accuracy', 'speed', 'interpretability'];
export const TASKS: Task[] = ['classification', 'regression'];

/** The one number that sums a run up: accuracy for classes, R² for quantities. */
export function headline(
  task: Task,
  metrics: Record<string, number> | null
): { name: 'accuracy' | 'r2'; value: number } | null {
  if (!metrics) return null;
  const name = task === 'classification' ? 'accuracy' : 'r2';
  const value = metrics[name];
  return typeof value === 'number' ? { name, value } : null;
}

export const isActive = (status: RunStatus) => status === 'queued' || status === 'running';

/** Parameters whose value differs from the default, which are the only ones worth sending. */
export function changedParams(
  values: Record<string, unknown>,
  defaults: Record<string, unknown>
): Record<string, unknown> {
  const changed: Record<string, unknown> = {};
  for (const [name, value] of Object.entries(values)) {
    if (JSON.stringify(value) !== JSON.stringify(defaults[name])) changed[name] = value;
  }
  return changed;
}

/** A list of whole numbers typed as "128, 64", or `null` if it is not one. */
export function parseIntList(text: string): number[] | null {
  const parts = text
    .split(/[,\s]+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0 || !parts.every((p) => /^-?\d+$/.test(p))) return null;
  return parts.map(Number);
}

/** How different the score on the training rows and on the test rows are, as a share. */
export function overfitGap(metrics: Record<string, number> | null, task: Task): number | null {
  if (!metrics) return null;
  const test = metrics[task === 'classification' ? 'accuracy' : 'r2'];
  const train = metrics.train_score;
  if (typeof test !== 'number' || typeof train !== 'number') return null;
  return train - test;
}
