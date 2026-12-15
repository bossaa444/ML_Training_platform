/** Picture file types the server reads. */
export const IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp'] as const;

/** For `<input type="file" accept=...>` when choosing a picture to classify. */
export const IMAGE_ACCEPT = IMAGE_EXTENSIONS.join(',');

/** For `<input type="file" accept=...>` when choosing a zip of class folders. */
export const ZIP_ACCEPT = '.zip,application/zip';

/** The server's default limit for one picture sent to be classified (10 MiB). */
export const MAX_PREDICT_IMAGE_BYTES = 10 * 1024 * 1024;

/** Why a picture cannot be classified, or null when it can be sent. */
export function checkPredictImage(file: { name: string; type: string; size: number }) {
  const typeOk = /^image\/(jpeg|png|bmp|gif|webp)$/i.test(file.type);
  if (!isImageName(file.name) && !typeOk) return 'notImage' as const;
  if (file.size > MAX_PREDICT_IMAGE_BYTES) return 'tooLarge' as const;
  return null;
}

export const isImageName = (name: string): boolean => {
  const lower = name.toLowerCase();
  return IMAGE_EXTENSIONS.some((extension) => lower.endsWith(extension));
};

export interface WarningInfo {
  /** The translation key, such as `warning.image.skipped.corrupt`. */
  key: string;
  /** The number after the colon (how many pictures), or null when there is none. */
  count: number | null;
}

/**
 * Split a version warning like `image.skipped.corrupt:3` into its translation key and count.
 * Warnings without a count (`dataset.encoding_replaced`) give `count: null`. Use
 * `t(info.key, { count: info.count ?? 0 })`.
 */
export function describeWarning(warning: string): WarningInfo {
  const colon = warning.lastIndexOf(':');
  if (colon < 0) return { key: `warning.${warning}`, count: null };
  const count = Number(warning.slice(colon + 1));
  return {
    key: `warning.${warning.slice(0, colon)}`,
    count: Number.isFinite(count) && warning.slice(colon + 1).trim() !== '' ? count : null
  };
}
