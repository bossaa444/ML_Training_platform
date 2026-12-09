import { beforeEach, describe, expect, it } from 'vitest';
import { setLocale } from '#lib/i18n/index.svelte.js';
import { describeStep, fromStep, newStep, problemText, toRecipe, type Item } from './steps.svelte';

const columns = [
  { name: 'id', type: 'BIGINT' },
  { name: 'temp', type: 'DOUBLE' }
];

beforeEach(() => setLocale('en'));

describe('newStep', () => {
  it('starts each kind empty, pointing at the first column where one is needed', () => {
    expect(newStep('drop_columns', columns)).toEqual({ op: 'drop_columns', columns: [] });
    expect(newStep('cast', columns)).toEqual({ op: 'cast', column: 'id', to: 'float' });
    expect(newStep('fill_missing', columns)).toMatchObject({ column: 'id', method: 'value' });
    expect(newStep('filter', columns)).toEqual({ op: 'filter', conditions: [] });
    expect(newStep('dedupe', columns)).toEqual({ op: 'dedupe', columns: [] });
    expect(newStep('formula', columns)).toEqual({ op: 'formula', name: '', expression: '' });
  });

  it('copes with a table that has no columns yet', () => {
    expect(newStep('cast', [])).toMatchObject({ column: '' });
  });
});

describe('describeStep', () => {
  it.each([
    [{ op: 'drop_columns', columns: ['a', 'b'] }, 'Remove columns: a, b'],
    [{ op: 'drop_columns', columns: [] }, 'Not finished yet'],
    [{ op: 'cast', column: 'id', to: 'text' }, 'Change id to Text'],
    [{ op: 'fill_missing', column: 'temp', method: 'value', value: '0' }, 'Fill empty temp with 0'],
    [{ op: 'fill_missing', column: 'temp', method: 'value', value: '' }, 'Not finished yet'],
    [{ op: 'fill_missing', column: 'temp', method: 'mean' }, 'Fill empty temp with its mean'],
    [{ op: 'fill_missing', column: 'temp', method: 'median' }, 'Fill empty temp with its median'],
    [
      { op: 'fill_missing', column: 'temp', method: 'previous' },
      'Fill empty temp from the row above'
    ],
    [{ op: 'dedupe', columns: [] }, 'Remove duplicate rows'],
    [{ op: 'dedupe', columns: ['id'] }, 'Remove duplicates by id'],
    [{ op: 'formula', name: 'f', expression: 'temp * 2' }, 'Add f = temp * 2'],
    [{ op: 'formula', name: '', expression: 'temp * 2' }, 'Not finished yet']
  ] as const)('%j', (step, text) => {
    expect(describeStep(step as never)).toBe(text);
  });

  it('lists the filter conditions that are complete and ignores the rest', () => {
    const step = {
      op: 'filter' as const,
      conditions: [
        { id: 1, column: 'temp', op: 'gt' as const, value: '5' },
        { id: 2, column: 'id', op: 'not_null' as const, value: '' },
        { id: 3, column: 'id', op: 'eq' as const, value: '' }
      ]
    };

    expect(describeStep(step)).toBe('Keep rows where temp is greater than 5 · id is not empty');
  });

  it('speaks the chosen language', () => {
    setLocale('th');

    expect(describeStep({ op: 'dedupe', columns: [] })).toBe('ลบแถวที่ซ้ำกัน');
  });
});

describe('toRecipe and fromStep', () => {
  it('sends only complete filter conditions, without the editor ids', () => {
    const items: Item[] = [
      {
        id: 1,
        step: {
          op: 'filter',
          conditions: [
            { id: 7, column: 'temp', op: 'gt', value: '5' },
            { id: 8, column: 'temp', op: 'gt', value: '' },
            { id: 9, column: 'id', op: 'is_null', value: '' }
          ]
        }
      },
      { id: 2, step: { op: 'drop_columns', columns: ['id'] } }
    ];

    expect(toRecipe(items)).toEqual({
      steps: [
        {
          op: 'filter',
          conditions: [
            { column: 'temp', op: 'gt', value: '5' },
            { column: 'id', op: 'is_null' }
          ]
        },
        { op: 'drop_columns', columns: ['id'] }
      ]
    });
  });

  it('turns a saved step back into an editable one with fresh ids', () => {
    let next = 100;
    const step = fromStep(
      {
        op: 'filter',
        conditions: [
          { column: 'id', op: 'gt', value: '1' },
          { column: 'id', op: 'not_null' }
        ]
      },
      () => next++
    );

    expect(step).toEqual({
      op: 'filter',
      conditions: [
        { id: 100, column: 'id', op: 'gt', value: '1' },
        { id: 101, column: 'id', op: 'not_null', value: '' }
      ]
    });
  });

  it('copies other steps rather than sharing them with the saved recipe', () => {
    const saved = { op: 'drop_columns' as const, columns: ['a'] };

    const copy = fromStep(saved, () => 1);
    if (copy.op === 'drop_columns') copy.columns.push('b');

    expect(saved.columns).toEqual(['a']);
  });
});

describe('problemText', () => {
  it('explains a known reason with its detail', () => {
    expect(problemText({ step: 0, reason: 'unknown_column', detail: 'temp' })).toBe(
      'There is no column named "temp" at this point.'
    );
    expect(problemText({ step: 1, reason: 'formula_unknown_function', detail: 'SQRT' })).toBe(
      '"SQRT" is not a function this tool knows.'
    );
  });

  it('still says something for a reason it does not know', () => {
    expect(problemText({ step: 0, reason: 'brand_new', detail: '' })).toBe(
      'This step cannot run (brand_new).'
    );
  });
});
