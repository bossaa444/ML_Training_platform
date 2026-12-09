import type { ColumnKind } from '#lib/api/datasets.js';

const NUMERIC = /^(U?(TINY|SMALL|BIG|HUGE)?INT(EGER)?|FLOAT|DOUBLE|REAL|DECIMAL)\b/i;
const TEMPORAL = /^(DATE|TIME|TIMESTAMP)/i;

/** What kind of values a DuckDB column type holds. Mirrors the server's classification. */
export function kindOfType(type: string): ColumnKind {
  const upper = type.trim().toUpperCase();
  if (upper === 'BOOLEAN') return 'boolean';
  if (NUMERIC.test(upper)) return 'numeric';
  if (TEMPORAL.test(upper)) return 'temporal';
  return 'text';
}

/** A cell value as plain text. Numbers keep every digit the server sent. */
export function cellText(value: unknown): string {
  if (value === null || value === undefined) return '';
  return String(value);
}

/** A statistic for a summary: at most six significant digits, grouped for the language. */
export function formatStat(value: number | string | null | undefined, localeTag = 'en-US'): string {
  if (value === null || value === undefined) return '–';
  if (typeof value === 'string') return value;
  return value.toLocaleString(localeTag, { maximumSignificantDigits: 6 });
}

export const percentText = (ratio: number, localeTag = 'en-US'): string =>
  ratio.toLocaleString(localeTag, {
    style: 'percent',
    maximumFractionDigits: ratio > 0 && ratio < 0.01 ? 2 : ratio < 0.1 ? 1 : 0
  });
