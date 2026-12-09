/**
 * Which rows of a very long table to draw for a scroll position.
 *
 * A scroll area has a maximum height (about 17 million pixels in Firefox, 33 million in Chrome),
 * so a million rows of 32px cannot each have their own pixels. Above `MAX_SPACER` the scroll
 * range is shrunk and mapped proportionally onto the rows: the scrollbar still spans the whole
 * table, with several rows per pixel of travel.
 */
export const ROW_HEIGHT = 32;
export const MAX_SPACER = 10_000_000;
export const OVERSCAN = 4;

export interface WindowInput {
  scrollTop: number;
  viewport: number;
  total: number;
  rowHeight?: number;
  maxSpacer?: number;
}

export interface RowWindow {
  /** Height of the scroll spacer in pixels. */
  spacer: number;
  /** First row to draw (includes the rows kept above the screen). */
  from: number;
  /** One past the last row to draw. */
  to: number;
  /** How far to shift the drawn rows up so the first visible row sits at the right pixel. */
  shift: number;
  /** The first row actually on screen, and one past the last. */
  firstVisible: number;
  lastVisible: number;
}

export function spacerHeight(
  total: number,
  rowHeight = ROW_HEIGHT,
  maxSpacer = MAX_SPACER
): number {
  return Math.min(total * rowHeight, maxSpacer);
}

export function visibleWindow(input: WindowInput): RowWindow {
  const { scrollTop, viewport, total } = input;
  const rowHeight = input.rowHeight ?? ROW_HEIGHT;
  const maxSpacer = input.maxSpacer ?? MAX_SPACER;
  const spacer = spacerHeight(total, rowHeight, maxSpacer);
  if (total <= 0) {
    return { spacer: 0, from: 0, to: 0, shift: 0, firstVisible: 0, lastVisible: 0 };
  }

  const viewRows = viewport / rowHeight;
  let firstExact: number;
  if (total * rowHeight <= maxSpacer) {
    firstExact = scrollTop / rowHeight;
  } else {
    const range = Math.max(1, spacer - viewport);
    const ratio = Math.min(1, Math.max(0, scrollTop / range));
    firstExact = ratio * Math.max(0, total - viewRows);
  }
  firstExact = Math.min(Math.max(0, firstExact), Math.max(0, total - viewRows));

  const firstVisible = Math.floor(firstExact);
  const lastVisible = Math.min(total, Math.ceil(firstExact + viewRows));
  const from = Math.max(0, firstVisible - OVERSCAN);
  const to = Math.min(total, lastVisible + OVERSCAN);
  const shift = (firstExact - firstVisible) * rowHeight + (firstVisible - from) * rowHeight;
  return { spacer, from, to, shift, firstVisible, lastVisible };
}
