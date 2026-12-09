import { describe, expect, it } from 'vitest';
import { formatBytes, formatCount, formatWhen } from './format';

describe('formatBytes', () => {
  it.each([
    [0, '0 B'],
    [999, '999 B'],
    [1024, '1 KB'],
    [1536, '1.5 KB'],
    [10 * 1024, '10 KB'],
    [312 * 1024 ** 2, '312 MB'],
    [Math.round(9.4 * 1024 ** 3), '9.4 GB'],
    [20 * 1024 ** 3, '20 GB'],
    [3 * 1024 ** 4, '3 TB'],
    [5000 * 1024 ** 4, '5,000 TB']
  ])('%i bytes', (bytes, text) => {
    expect(formatBytes(bytes)).toBe(text);
  });

  it('shows a dash for values that are not sizes', () => {
    expect(formatBytes(-1)).toBe('–');
    expect(formatBytes(Number.NaN)).toBe('–');
  });

  it('follows the locale for separators', () => {
    expect(formatBytes(1536, 'de-DE')).toBe('1,5 KB');
  });
});

describe('formatCount', () => {
  it('groups digits', () => {
    expect(formatCount(48_203_117)).toBe('48,203,117');
  });

  it('shows a dash when the count is not known yet', () => {
    expect(formatCount(null)).toBe('–');
    expect(formatCount(undefined)).toBe('–');
  });

  it('keeps zero', () => {
    expect(formatCount(0)).toBe('0');
  });
});

describe('formatWhen', () => {
  it('formats a valid time', () => {
    expect(formatWhen('2026-12-09T10:00:00Z', 'en-US')).toMatch(/2026/);
  });

  it('shows a dash for garbage', () => {
    expect(formatWhen('not a date')).toBe('–');
  });
});
