/**
 * Identity code. Each digit of an item's number maps to one insulation colour, so a
 * three-band tag is a reversible, permanent encoding of the number: 14 -> black, brown, yellow.
 * Numbers above 999 keep only their last three digits in the tag; the printed number is
 * always shown next to it, so the tag never has to be decoded to be understood.
 */
export const BAND_COLORS = [
  'black',
  'brown',
  'red',
  'orange',
  'yellow',
  'green',
  'blue',
  'teal',
  'grey',
  'white'
] as const;

export type BandColor = (typeof BAND_COLORS)[number];
export type IdKind = 'DS' | 'RUN' | 'JOB';

export function bandsFor(n: number): [BandColor, BandColor, BandColor] {
  if (!Number.isInteger(n) || n < 0) {
    throw new RangeError('id number must be a non-negative integer');
  }
  const v = n % 1000;
  return [
    BAND_COLORS[Math.floor(v / 100)],
    BAND_COLORS[Math.floor(v / 10) % 10],
    BAND_COLORS[v % 10]
  ];
}

export function formatId(kind: IdKind, n: number): string {
  return `${kind}-${String(n).padStart(3, '0')}`;
}
