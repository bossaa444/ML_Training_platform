import { describe, expect, it } from 'vitest';
import {
  bestFirstDescending,
  bestIndex,
  changedParams,
  headline,
  isActive,
  modelName,
  overfitGap,
  parseIntList,
  parseRunIds
} from './models';

describe('comparing runs', () => {
  it('reads run numbers from the address, ignoring junk, repeats and extras', () => {
    expect(parseRunIds('3,5,7')).toEqual([3, 5, 7]);
    expect(parseRunIds('3,x,3,0,-1,4.5,9')).toEqual([3, 9]);
    expect(parseRunIds('1,2,3,4,5,6')).toEqual([1, 2, 3, 4]);
    expect(parseRunIds(null)).toEqual([]);
    expect(parseRunIds('')).toEqual([]);
  });

  it('finds the best score, with the smaller number winning for errors', () => {
    expect(bestIndex([0.8, 0.95, 0.9], false)).toBe(1);
    expect(bestIndex([5, 2, 9], true)).toBe(1);
    expect(bestIndex([0.8, undefined], false)).toBeNull(); // nothing to compare against
    expect(bestIndex([0.9, 0.9], false)).toBeNull(); // a tie has no winner
    expect(bestIndex([undefined, 0.7, 0.9], false)).toBe(2);
  });

  it('sorts errors upward and every other score downward', () => {
    expect(bestFirstDescending('accuracy')).toBe(true);
    expect(bestFirstDescending('rmse')).toBe(false);
    expect(bestFirstDescending('created')).toBe(true);
  });
});

describe('modelName', () => {
  it('uses the well known name, and the id for a model it has not heard of', () => {
    expect(modelName('xgboost')).toBe('XGBoost');
    expect(modelName('neural_network')).toBe('Neural Network (MLP)');
    expect(modelName('brand_new')).toBe('brand_new');
  });
});

describe('headline', () => {
  it('is accuracy for classes and R² for quantities', () => {
    expect(headline('classification', { accuracy: 0.9, r2: 0.1 })).toEqual({
      name: 'accuracy',
      value: 0.9
    });
    expect(headline('regression', { accuracy: 0.9, r2: 0.7 })).toEqual({ name: 'r2', value: 0.7 });
  });

  it('is accuracy for picture classification', () => {
    expect(headline('image_classification', { accuracy: 0.8, r2: 0.1 })).toEqual({
      name: 'accuracy',
      value: 0.8
    });
  });

  it('is nothing for a run with no scores yet', () => {
    expect(headline('regression', null)).toBeNull();
    expect(headline('regression', { rmse: 1 })).toBeNull();
  });
});

describe('isActive', () => {
  it('is true until the run has ended', () => {
    expect(isActive('queued')).toBe(true);
    expect(isActive('running')).toBe(true);
    expect(isActive('succeeded')).toBe(false);
    expect(isActive('failed')).toBe(false);
    expect(isActive('cancelled')).toBe(false);
  });
});

describe('changedParams', () => {
  it('keeps only what differs from the defaults, lists included', () => {
    const defaults = { n_estimators: 100, hidden_layers: [128, 64], kernel: 'rbf' };

    expect(
      changedParams({ n_estimators: 100, hidden_layers: [128, 32], kernel: 'rbf' }, defaults)
    ).toEqual({ hidden_layers: [128, 32] });
    expect(changedParams(defaults, defaults)).toEqual({});
  });
});

describe('parseIntList', () => {
  it.each([
    ['128, 64', [128, 64]],
    ['32', [32]],
    ['16 8 4', [16, 8, 4]],
    ['64,32 ,16', [64, 32, 16]]
  ])('%s', (text, expected) => {
    expect(parseIntList(text)).toEqual(expected);
  });

  it.each(['', '  ', 'a, b', '1.5', '12;3'])('refuses %j', (text) => {
    expect(parseIntList(text)).toBeNull();
  });
});

describe('overfitGap', () => {
  it('is how much better the model does on the rows it learned from', () => {
    expect(overfitGap({ accuracy: 0.8, train_score: 0.99 }, 'classification')).toBeCloseTo(0.19);
    expect(overfitGap({ r2: 0.9, train_score: 0.91 }, 'regression')).toBeCloseTo(0.01);
  });

  it('is nothing when a score is missing', () => {
    expect(overfitGap(null, 'regression')).toBeNull();
    expect(overfitGap({ r2: 0.9 }, 'regression')).toBeNull();
  });
});
