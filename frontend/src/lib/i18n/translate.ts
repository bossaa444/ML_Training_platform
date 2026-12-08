export const LOCALES = ['th', 'en', 'zh'] as const;
export type Locale = (typeof LOCALES)[number];

/** Names are written in their own language so a user can always find theirs. */
export const LOCALE_NAMES: Record<Locale, string> = {
  th: 'ไทย',
  en: 'English',
  zh: '中文'
};

export type Dictionary = Record<string, string>;
export type Params = Record<string, string | number>;

export function isLocale(value: unknown): value is Locale {
  return typeof value === 'string' && (LOCALES as readonly string[]).includes(value);
}

/** Stored choice wins; otherwise the browser language; otherwise Thai (the team's default). */
export function detectLocale(stored: string | null, browser: string | undefined): Locale {
  if (isLocale(stored)) return stored;
  const lang = (browser ?? '').toLowerCase();
  if (lang.startsWith('th')) return 'th';
  if (lang.startsWith('zh')) return 'zh';
  if (lang.startsWith('en')) return 'en';
  return 'th';
}

/** Look up `key`, fall back to English, then to the key itself, and fill `{name}` placeholders. */
export function translate(
  dict: Dictionary,
  fallback: Dictionary,
  key: string,
  params?: Params
): string {
  const template = dict[key] ?? fallback[key] ?? key;
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in params ? String(params[name]) : match
  );
}
