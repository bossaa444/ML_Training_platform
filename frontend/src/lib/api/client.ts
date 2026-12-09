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

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, 'api.unreachable');
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ErrorBody | null;
    throw new ApiError(response.status, body?.code ?? 'api.error', body?.params ?? {});
  }
  return (await response.json()) as T;
}
