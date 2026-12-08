import { describe, expect, it } from 'vitest';
import en from './en.json';
import th from './th.json';
import zh from './zh.json';
import { LOCALES, detectLocale, translate } from './translate';

const dictionaries = { th, en, zh } as const;
const placeholders = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();

describe('dictionaries', () => {
  it('have exactly the same keys in every language', () => {
    const reference = Object.keys(en).sort();
    for (const locale of LOCALES) {
      expect(Object.keys(dictionaries[locale]).sort(), locale).toEqual(reference);
    }
  });

  it('have no empty values', () => {
    for (const locale of LOCALES) {
      for (const [key, value] of Object.entries(dictionaries[locale])) {
        expect(value.trim(), `${locale}:${key}`).not.toBe('');
      }
    }
  });

  it('use the same placeholders in every language', () => {
    for (const [key, value] of Object.entries(en)) {
      for (const locale of LOCALES) {
        const other = (dictionaries[locale] as Record<string, string>)[key];
        expect(placeholders(other), `${locale}:${key}`).toEqual(placeholders(value));
      }
    }
  });
});

describe('translate', () => {
  it('fills placeholders', () => {
    expect(translate(en, en, 'jobs.running', { count: 3 })).toBe('3 running');
    expect(translate(zh, en, 'api.ready', { version: '0.1.0' })).toBe('API 已就绪 (v0.1.0)');
  });

  it('leaves an unknown placeholder visible instead of hiding it', () => {
    expect(translate(en, en, 'jobs.running', {})).toBe('{count} running');
  });

  it('falls back to English, then to the key', () => {
    expect(translate({}, en, 'nav.datasets')).toBe('Datasets');
    expect(translate({}, {}, 'no.such.key')).toBe('no.such.key');
  });
});

describe('detectLocale', () => {
  it('prefers a valid stored choice', () => {
    expect(detectLocale('zh', 'en-US')).toBe('zh');
  });

  it('ignores an invalid stored value and uses the browser language', () => {
    expect(detectLocale('xx', 'en-GB')).toBe('en');
    expect(detectLocale(null, 'zh-CN')).toBe('zh');
    expect(detectLocale(null, 'th-TH')).toBe('th');
  });

  it('defaults to Thai', () => {
    expect(detectLocale(null, 'fr-FR')).toBe('th');
    expect(detectLocale(null, undefined)).toBe('th');
  });
});
