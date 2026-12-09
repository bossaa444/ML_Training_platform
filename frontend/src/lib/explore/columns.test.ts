import { describe, expect, it } from 'vitest';
import { cellText, formatStat, kindOfType, percentText } from './columns';

describe('kindOfType', () => {
  it.each([
    ['BIGINT', 'numeric'],
    ['INTEGER', 'numeric'],
    ['UBIGINT', 'numeric'],
    ['DOUBLE', 'numeric'],
    ['DECIMAL(18,3)', 'numeric'],
    ['BOOLEAN', 'boolean'],
    ['DATE', 'temporal'],
    ['TIMESTAMP', 'temporal'],
    ['TIMESTAMP WITH TIME ZONE', 'temporal'],
    ['VARCHAR', 'text'],
    ['BLOB', 'text'],
    ['STRUCT(a INTEGER)', 'text']
  ])('%s is %s', (type, kind) => {
    expect(kindOfType(type)).toBe(kind);
  });
});

describe('cellText', () => {
  it('leaves nulls empty and keeps numbers exact', () => {
    expect(cellText(null)).toBe('');
    expect(cellText(0)).toBe('0');
    expect(cellText(12345678901)).toBe('12345678901');
    expect(cellText(0.1 + 0.2)).toBe('0.30000000000000004');
    expect(cellText(false)).toBe('false');
    expect(cellText('สวัสดี')).toBe('สวัสดี');
  });
});

describe('formatStat', () => {
  it('limits digits and handles missing values', () => {
    expect(formatStat(null)).toBe('–');
    expect(formatStat(1234.56789123)).toBe('1,234.57');
    expect(formatStat(0.000123456789)).toBe('0.000123457');
    expect(formatStat('2026-01-01')).toBe('2026-01-01');
  });
});

describe('percentText', () => {
  it('shows small shares without rounding them to zero', () => {
    expect(percentText(0)).toBe('0%');
    expect(percentText(0.0042)).toBe('0.42%');
    expect(percentText(0.256)).toBe('26%');
    expect(percentText(1)).toBe('100%');
  });
});
