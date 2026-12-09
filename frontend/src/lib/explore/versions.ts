import type { Version } from '#lib/api/datasets.js';

/**
 * The version a page should show. A version number in the address wins; otherwise the newest
 * version that is ready, so a new version still being built does not hide the data. If none is
 * ready, the newest one is shown so the user can see why. `versions` is newest first.
 */
export function pickVersion(versions: Version[], requested: number | null): Version | null {
  if (requested !== null) {
    const asked = versions.find((v) => v.version === requested);
    if (asked) return asked;
  }
  return versions.find((v) => v.status === 'ready') ?? versions[0] ?? null;
}

/** `path` with a query string made from `params`; entries that are `undefined` are left out. */
export function withQuery(path: string, params: Record<string, string | number | undefined>) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) query.set(key, String(value));
  }
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}

/** `?v=2` as a number, or null if absent or not a whole number above zero. */
export function requestedVersion(search: { get(name: string): string | null }): number | null {
  const raw = search.get('v');
  if (raw === null || !/^\d+$/.test(raw)) return null;
  const number = Number(raw);
  return number > 0 ? number : null;
}
