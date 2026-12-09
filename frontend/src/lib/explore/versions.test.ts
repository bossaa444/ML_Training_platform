import { describe, expect, it } from 'vitest';
import type { Version } from '#lib/api/datasets.js';
import { pickVersion, requestedVersion, withQuery } from './versions';

const v = (version: number, status: Version['status']): Version => ({ version, status }) as Version;

describe('pickVersion', () => {
  const list = [v(3, 'processing'), v(2, 'ready'), v(1, 'ready')];

  it('prefers the newest ready version over one still being built', () => {
    expect(pickVersion(list, null)?.version).toBe(2);
  });

  it('shows the version asked for, even if it is not ready', () => {
    expect(pickVersion(list, 3)?.version).toBe(3);
    expect(pickVersion(list, 1)?.version).toBe(1);
  });

  it('ignores a version that does not exist', () => {
    expect(pickVersion(list, 9)?.version).toBe(2);
  });

  it('falls back to the newest when none is ready, so the reason can be shown', () => {
    expect(pickVersion([v(2, 'failed'), v(1, 'failed')], null)?.version).toBe(2);
  });

  it('returns nothing for a dataset without versions', () => {
    expect(pickVersion([], null)).toBeNull();
  });
});

describe('withQuery', () => {
  it('adds the entries that have a value', () => {
    expect(withQuery('/datasets/4', { v: 2, tab: undefined })).toBe('/datasets/4?v=2');
    expect(withQuery('/datasets/4', { v: 2, tab: 'columns' })).toBe('/datasets/4?v=2&tab=columns');
  });

  it('leaves the path alone when there is nothing to add', () => {
    expect(withQuery('/datasets/4', {})).toBe('/datasets/4');
  });
});

describe('requestedVersion', () => {
  it.each([
    ['v=2', 2],
    ['v=12', 12],
    ['', null],
    ['v=0', null],
    ['v=-1', null],
    ['v=abc', null],
    ['v=2.5', null]
  ])('%s -> %s', (query, expected) => {
    expect(requestedVersion(new URLSearchParams(query))).toBe(expected);
  });
});
