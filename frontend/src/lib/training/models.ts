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
  neural_network: 'Neural Network (MLP)',
  resnet18: 'ResNet-18',
  resnet50: 'ResNet-50',
  mobilenet_v2: 'MobileNetV2',
  efficientnet_b0: 'EfficientNet-B0',
  custom_cnn: 'Custom CNN'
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
  const name = task === 'regression' ? 'r2' : 'accuracy';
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
  const test = metrics[task === 'regression' ? 'r2' : 'accuracy'];
  const train = metrics.train_score;
  if (typeof test !== 'number' || typeof train !== 'number') return null;
  return train - test;
}

/** What a list of runs can be sorted by: time first, then the scores people compare. */
export const SORTS = ['created', 'accuracy', 'f1_macro', 'roc_auc', 'r2', 'rmse', 'mae'] as const;

/** Scores where a smaller number is the better one. */
export const LOWER_IS_BETTER = new Set(['rmse', 'mae', 'median_abs_error', 'log_loss']);

/** The most runs the compare page shows side by side. */
export const MAX_COMPARE = 4;

/** The desc flag for the API that puts the best first: biggest, unless smaller is better. */
export const bestFirstDescending = (sort: string): boolean => !LOWER_IS_BETTER.has(sort);

/** Run numbers from ?runs=3,5,7: whole numbers above zero, no repeats, at most MAX_COMPARE. */
export function parseRunIds(text: string | null): number[] {
  if (!text) return [];
  const ids = text
    .split(',')
    .filter((part) => /^\d+$/.test(part))
    .map(Number)
    .filter((n) => n > 0);
  return [...new Set(ids)].slice(0, MAX_COMPARE);
}

/** The position of the best score in the list, or null if fewer than two runs have one or they tie. */
export function bestIndex(values: (number | undefined)[], lowerIsBetter: boolean): number | null {
  const scored = values.flatMap((v, i) =>
    typeof v === 'number' && Number.isFinite(v) ? [[v, i]] : []
  );
  if (scored.length < 2) return null;
  const pick = lowerIsBetter ? Math.min : Math.max;
  const target = pick(...scored.map(([v]) => v));
  const winners = scored.filter(([v]) => v === target);
  return winners.length === 1 ? winners[0][1] : null;
}
