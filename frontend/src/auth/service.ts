import { apiUrl, readApiError } from '../lib/api';
import type { AuthUser, TokenResponse } from './types';

function csrfToken(): string {
  const cookie = document.cookie.split('; ').find((item) => item.startsWith('mobilitymate_csrf='));
  return cookie ? decodeURIComponent(cookie.slice('mobilitymate_csrf='.length)) : '';
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...init,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!response.ok) throw await readApiError(response);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const authService = {
  login(email: string, password: string, expectedRole?: 'passenger' | 'driver' | 'admin') {
    return request<TokenResponse>('auth/login', { method: 'POST', body: JSON.stringify({ email, password, ...(expectedRole ? { expected_role: expectedRole } : {}) }) });
  },
  register(values: { full_name: string; email: string; phone_number: string; password: string }) {
    return request<AuthUser>('auth/register', { method: 'POST', body: JSON.stringify(values) });
  },
  async refresh() {
    if (refreshInFlight) return refreshInFlight;
    refreshInFlight = request<TokenResponse>('auth/refresh', {
      method: 'POST',
      headers: { 'X-CSRF-Token': csrfToken() },
    }).finally(() => { refreshInFlight = null; });
    return refreshInFlight;
  },
  async logout() {
    await request<void>('auth/logout', {
      method: 'POST',
      headers: { 'X-CSRF-Token': csrfToken() },
    });
  },
  me(accessToken: string) {
    return request<AuthUser>('auth/me', { headers: { Authorization: `Bearer ${accessToken}` } });
  },
  async authenticated<T>(accessToken: string, path: string, onToken: (token: string) => void, init?: RequestInit): Promise<T> {
    const send = (token: string) => fetch(apiUrl(path), {
      ...init,
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, ...init?.headers },
    });
    let response = await send(accessToken);
    if (response.status === 401) {
      const tokens = await this.refresh();
      onToken(tokens.access_token);
      response = await send(tokens.access_token);
    }
    if (!response.ok) throw await readApiError(response);
    return response.json() as Promise<T>;
  },
  async authenticatedBlob(accessToken: string, path: string, onToken: (token: string) => void): Promise<Blob> {
    const send = (token: string) => fetch(apiUrl(path), { credentials: 'include', headers: { Authorization: `Bearer ${token}` } });
    let response = await send(accessToken);
    if (response.status === 401) {
      const tokens = await this.refresh();
      onToken(tokens.access_token);
      response = await send(tokens.access_token);
    }
    if (!response.ok) throw await readApiError(response);
    return response.blob();
  },
};

let refreshInFlight: Promise<TokenResponse> | null = null;
