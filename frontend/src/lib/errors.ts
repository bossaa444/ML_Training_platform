import { ApiError } from '#lib/api/client.js';
import { formatBytes } from '#lib/format.js';
import { has, localeTag, t } from '#lib/i18n/index.svelte.js';

export interface ErrorInfo {
  code: string;
  params: Record<string, unknown>;
}

export function toErrorInfo(error: unknown): ErrorInfo {
  return error instanceof ApiError
    ? { code: error.code, params: error.params }
    : { code: 'api.error', params: {} };
}

/** The message for an error code, in the user's language. Unknown codes get a generic message. */
export function messageFor(info: ErrorInfo): string {
  const key = `error.${info.code}`;
  if (!has(key)) return t('error.api.error');
  const params: Record<string, string | number> = {};
  // whatever the server put in the error fills the message: numbers and text as they are, a
  // list (the columns a table lacks) joined into one line
  for (const [name, value] of Object.entries(info.params)) {
    if (typeof value === 'number' || typeof value === 'string') params[name] = value;
    else if (Array.isArray(value)) params[name] = value.join(', ');
  }
  if (typeof info.params.limit_bytes === 'number') {
    params.limit = formatBytes(info.params.limit_bytes, localeTag());
  }
  return t(key, params);
}

export const describeError = (error: unknown): string => messageFor(toErrorInfo(error));

/** A stage name the server reports, in the user's language, or the raw text if it has none. */
export function stageLabel(stage: string): string {
  const key = `jobs.stage.${stage}`;
  return has(key) ? t(key) : stage;
}
