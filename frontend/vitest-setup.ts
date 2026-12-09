import '@testing-library/jest-dom/vitest';

// jsdom has no layout, so it also has no ResizeObserver (Svelte's bind:clientHeight uses one).
// Elements report a height of 0 here, which is enough for the tests that render a table.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
