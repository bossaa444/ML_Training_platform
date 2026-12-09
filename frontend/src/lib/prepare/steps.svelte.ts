import type { Column } from '#lib/api/datasets.js';
import type { Recipe, Step, StepOp, StepProblem } from '#lib/api/prepare.js';
import { ready, type DraftFilter } from '#lib/components/FilterBar.svelte';
import { has, t } from '#lib/i18n/index.svelte.js';

/** A step as the editor holds it: filter conditions carry an id so the list can be edited. */
export type UiStep = Exclude<Step, { op: 'filter' }> | { op: 'filter'; conditions: DraftFilter[] };

export interface Item {
  id: number;
  step: UiStep;
}

/** A new, empty step of a kind, ready to be filled in. */
export function newStep(op: StepOp, columns: Column[]): UiStep {
  const first = columns[0]?.name ?? '';
  switch (op) {
    case 'drop_columns':
      return { op, columns: [] };
    case 'cast':
      return { op, column: first, to: 'float' };
    case 'fill_missing':
      return { op, column: first, method: 'value', value: '' };
    case 'filter':
      return { op, conditions: [] };
    case 'dedupe':
      return { op, columns: [] };
    case 'formula':
      return { op, name: '', expression: '' };
  }
}

/** The recipe to send. Half-typed filter conditions are left out; the server then says the
 * step is incomplete. */
export function toRecipe(items: Item[]): Recipe {
  return {
    steps: items.map(({ step }): Step => {
      if (step.op !== 'filter') return $state.snapshot(step) as Step;
      return { op: 'filter', conditions: ready($state.snapshot(step.conditions) as DraftFilter[]) };
    })
  };
}

/** A step from a saved recipe, with fresh ids for its filter conditions. */
export function fromStep(step: Step, nextId: () => number): UiStep {
  // snapshot, not structuredClone: the saved recipes live in reactive state, and a reactive
  // proxy cannot be structured-cloned
  if (step.op !== 'filter') return $state.snapshot(step) as UiStep;
  return {
    op: 'filter',
    conditions: step.conditions.map((c) => ({
      id: nextId(),
      column: c.column,
      op: c.op,
      value: c.value ?? ''
    }))
  };
}

/** One line saying what a step does, in the user's language. */
export function describeStep(step: UiStep): string {
  const incomplete = t('prepare.sum.incomplete');
  switch (step.op) {
    case 'drop_columns':
      return step.columns.length
        ? t('prepare.sum.drop_columns', { columns: step.columns.join(', ') })
        : incomplete;
    case 'cast':
      return step.column
        ? t('prepare.sum.cast', { column: step.column, type: t(`prepare.type.${step.to}`) })
        : incomplete;
    case 'fill_missing':
      if (!step.column) return incomplete;
      if (step.method !== 'value')
        return t(`prepare.sum.fill_${step.method}`, { column: step.column });
      return step.value
        ? t('prepare.sum.fill_value', { column: step.column, value: step.value })
        : incomplete;
    case 'filter': {
      const parts = ready(step.conditions).map((c) =>
        [c.column, t(`explore.op.${c.op}`), c.value].filter((x) => x !== undefined).join(' ')
      );
      return parts.length ? t('prepare.sum.filter', { conditions: parts.join(' · ') }) : incomplete;
    }
    case 'dedupe':
      return step.columns.length
        ? t('prepare.sum.dedupe_by', { columns: step.columns.join(', ') })
        : t('prepare.sum.dedupe');
    case 'formula':
      return step.name && step.expression
        ? t('prepare.sum.formula', { name: step.name, expression: step.expression })
        : incomplete;
  }
}

/** What went wrong with a step, in the user's language. Unknown reasons still show the code. */
export function problemText(problem: StepProblem): string {
  const key = `prepare.problem.${problem.reason}`;
  if (has(key)) return t(key, { detail: problem.detail });
  return t('prepare.problem.other', { reason: problem.reason });
}
