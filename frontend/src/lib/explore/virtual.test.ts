import { describe, expect, it } from 'vitest';
import { MAX_SPACER, OVERSCAN, ROW_HEIGHT, spacerHeight, visibleWindow } from './virtual';

const view = (scrollTop: number, total: number, viewport = 320) =>
  visibleWindow({ scrollTop, viewport, total });

describe('visibleWindow', () => {
  it('draws only the rows on screen plus a few spare ones', () => {
    const w = view(0, 1_000);

    expect(w.firstVisible).toBe(0);
    expect(w.lastVisible).toBe(10); // 320px / 32px
    expect(w.from).toBe(0);
    expect(w.to).toBe(10 + OVERSCAN);
  });

  it('follows the scroll position one pixel at a time', () => {
    const w = view(ROW_HEIGHT * 100 + 8, 1_000);

    expect(w.firstVisible).toBe(100);
    expect(w.from).toBe(100 - OVERSCAN);
    // the first visible row sits 8px above the top edge, plus the spare rows drawn above it
    expect(w.shift).toBeCloseTo(8 + OVERSCAN * ROW_HEIGHT);
  });

  it('never draws past the last row', () => {
    const w = view(1_000_000, 50);

    expect(w.lastVisible).toBe(50);
    expect(w.to).toBe(50);
    expect(w.firstVisible).toBe(40);
  });

  it('draws nothing for an empty table', () => {
    expect(view(0, 0)).toMatchObject({ spacer: 0, from: 0, to: 0 });
  });

  it('keeps the scroll area below the browser limit for a very long table', () => {
    expect(spacerHeight(1_000_000)).toBe(MAX_SPACER);
    expect(spacerHeight(100)).toBe(100 * ROW_HEIGHT);
  });

  it('reaches every row of a million-row table from top to bottom', () => {
    const total = 1_000_000;
    const top = view(0, total);
    const bottom = view(MAX_SPACER - 320, total);
    const middle = view((MAX_SPACER - 320) / 2, total);

    expect(top.firstVisible).toBe(0);
    expect(bottom.lastVisible).toBe(total);
    expect(middle.firstVisible).toBeGreaterThan(total * 0.49);
    expect(middle.firstVisible).toBeLessThan(total * 0.51);
  });

  it('moves forward as the scrollbar moves, never backwards', () => {
    let previous = -1;
    for (let top = 0; top <= MAX_SPACER - 320; top += 250_000) {
      const { firstVisible } = view(top, 1_000_000);
      expect(firstVisible).toBeGreaterThanOrEqual(previous);
      previous = firstVisible;
    }
  });

  it('draws a bounded number of rows however long the table is', () => {
    const w = view(5_000_000, 50_000_000);

    expect(w.to - w.from).toBeLessThanOrEqual(10 + 1 + 2 * OVERSCAN + 1);
  });
});
