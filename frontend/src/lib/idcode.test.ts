import { describe, expect, it } from 'vitest';
import { BAND_COLORS, bandsFor, formatId } from './idcode';

describe('bandsFor', () => {
  it('maps each digit to its colour', () => {
    expect(bandsFor(14)).toEqual(['black', 'brown', 'yellow']);
    expect(bandsFor(0)).toEqual(['black', 'black', 'black']);
    expect(bandsFor(231)).toEqual(['red', 'orange', 'brown']);
    expect(bandsFor(999)).toEqual(['white', 'white', 'white']);
  });

  it('is reversible for every number below 1000', () => {
    for (let n = 0; n < 1000; n++) {
      const digits = bandsFor(n).map((b) => BAND_COLORS.indexOf(b));
      expect(digits[0] * 100 + digits[1] * 10 + digits[2]).toBe(n);
    }
  });

  it('keeps the last three digits for larger numbers', () => {
    expect(bandsFor(1014)).toEqual(bandsFor(14));
  });

  it.each([-1, 1.5, Number.NaN])('rejects %s', (bad) => {
    expect(() => bandsFor(bad)).toThrow(RangeError);
  });
});

describe('formatId', () => {
  it('pads to three digits', () => {
    expect(formatId('DS', 14)).toBe('DS-014');
    expect(formatId('RUN', 231)).toBe('RUN-231');
    expect(formatId('JOB', 5)).toBe('JOB-005');
  });

  it('does not truncate larger numbers', () => {
    expect(formatId('RUN', 12345)).toBe('RUN-12345');
  });
});
