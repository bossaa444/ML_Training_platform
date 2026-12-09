import en from './en.json';
import th from './th.json';
import zh from './zh.json';
import { detectLocale, translate, type Dictionary, type Locale, type Params } from './translate';

export { LOCALES, LOCALE_NAMES, type Locale } from './translate';

const DICTIONARIES: Record<Locale, Dictionary> = { th, en, zh };
const STORAGE_KEY = 'mltp.locale';

/** Mutate `.locale`, never reassign the object: components read it reactively. */
export const i18n = $state<{ locale: Locale }>({ locale: 'th' });

function apply(locale: Locale): void {
  i18n.locale = locale;
  if (typeof document !== 'undefined') document.documentElement.lang = locale;
}

export function initLocale(): void {
  const stored = typeof localStorage === 'undefined' ? null : localStorage.getItem(STORAGE_KEY);
  const browser = typeof navigator === 'undefined' ? undefined : navigator.language;
  apply(detectLocale(stored, browser));
}

export function setLocale(locale: Locale): void {
  apply(locale);
  try {
    localStorage.setItem(STORAGE_KEY, locale);
  } catch {
    // Private mode or blocked storage: the choice still applies for this session.
  }
}

export function t(key: string, params?: Params): string {
  return translate(DICTIONARIES[i18n.locale], DICTIONARIES.en, key, params);
}

/** True if the English dictionary has `key`, so a caller can fall back to raw text. */
export function has(key: string): boolean {
  return key in DICTIONARIES.en;
}

const TAGS: Record<Locale, string> = { th: 'th-TH', en: 'en-US', zh: 'zh-CN' };

/** BCP 47 tag for number and date formatting. Thai dates use the Buddhist calendar, as Thais read them. */
export function localeTag(): string {
  return TAGS[i18n.locale];
}
