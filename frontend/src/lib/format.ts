const UNITS = ['B', 'KB', 'MB', 'GB', 'TB'] as const;

/** 1536 -> "1.5 KB". Binary units, as the operating system shows file sizes. */
export function formatBytes(bytes: number, localeTag = 'en-US'): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '–';
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < UNITS.length - 1) {
    value /= 1024;
    unit++;
  }
  const digits = unit === 0 || value >= 10 ? 0 : 1;
  const text = value.toLocaleString(localeTag, {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits
  });
  return `${text} ${UNITS[unit]}`;
}

export function formatCount(value: number | null | undefined, localeTag = 'en-US'): string {
  return value === null || value === undefined ? '–' : value.toLocaleString(localeTag);
}

export function formatWhen(iso: string, localeTag = 'en-US'): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '–';
  return date.toLocaleString(localeTag, { dateStyle: 'medium', timeStyle: 'short' });
}
