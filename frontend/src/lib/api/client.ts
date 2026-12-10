/** An error from the API: a code the interface translates, never a sentence. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly params: Record<string, unknown> = {}
  ) {
    super(code);
  }
}

interface ErrorBody {
  code?: string;
  params?: Record<string, unknown>;
}

let onLoginRequired: (() => void) | null = null;

/** Called whenever the server says the login has ended, so the page can show the login form. */
export function setLoginRequiredHandler(handler: (() => void) | null) {
  onLoginRequired = handler;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, 'api.unreachable');
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ErrorBody | null;
    const code = body?.code ?? 'api.error';
    if (response.status === 401 && code === 'auth.required') onLoginRequired?.();
    throw new ApiError(response.status, code, body?.params ?? {});
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
