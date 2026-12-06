const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL;

export const API_BASE_URL = configuredApiBaseUrl || 'http://localhost:8000/api/v1';

export function apiUrl(path: string): string {
  return `${API_BASE_URL.replace(/\/$/, '')}/${path.replace(/^\//, '')}`;
}

export type ApiError = { error?: { message?: string; fields?: Record<string, string> }; detail?: string };

export class ApiRequestError extends Error {
  constructor(message: string, readonly fields: Record<string, string> = {}, readonly statusCode?: number) {
    super(message);
    this.name = 'ApiRequestError';
  }
}

export async function readApiError(response: Response): Promise<ApiRequestError> {
  try {
    const body = (await response.json()) as ApiError;
    return new ApiRequestError(
      body.error?.message ?? body.detail ?? 'Something went wrong. Please try again.',
      body.error?.fields ?? {},
      response.status,
    );
  } catch {
    return new ApiRequestError('Something went wrong. Please try again.', {}, response.status);
  }
}
