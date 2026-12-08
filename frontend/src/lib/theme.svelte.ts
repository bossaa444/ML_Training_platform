export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'mltp.theme';

/** Mutate `.value`, never reassign the object. Light is the default for office desks. */
export const theme = $state<{ value: Theme }>({ value: 'light' });

export function isTheme(value: unknown): value is Theme {
  return value === 'light' || value === 'dark';
}

function apply(value: Theme): void {
  theme.value = value;
  if (typeof document !== 'undefined') document.documentElement.dataset.theme = value;
}

export function initTheme(): void {
  const stored = typeof localStorage === 'undefined' ? null : localStorage.getItem(STORAGE_KEY);
  apply(isTheme(stored) ? stored : 'light');
}

export function setTheme(value: Theme): void {
  apply(value);
  try {
    localStorage.setItem(STORAGE_KEY, value);
  } catch {
    // Storage blocked: the choice still applies for this session.
  }
}
