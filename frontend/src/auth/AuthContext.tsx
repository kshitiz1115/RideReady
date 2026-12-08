import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { authService } from './service';
import type { AuthUser } from './types';

interface AuthContextValue {
  user: AuthUser | null;
  accessToken: string | null;
  loading: boolean;
  login(email: string, password: string, expectedRole?: 'passenger' | 'driver' | 'admin'): Promise<void>;
  register(values: { full_name: string; email: string; phone_number: string; password: string }): Promise<void>;
  logout(): Promise<void>;
  hasRole(...roles: AuthUser['roles']): boolean;
  apiRequest<T>(path: string, init?: RequestInit): Promise<T>;
  apiBlob(path: string): Promise<Blob>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const establish = useCallback(async (token: string) => {
    const profile = await authService.me(token);
    setAccessToken(token);
    setUser(profile);
  }, []);

  useEffect(() => {
    let mounted = true;
    authService.refresh()
      .then((tokens) => authService.me(tokens.access_token).then((profile) => {
        if (mounted) {
          setAccessToken(tokens.access_token);
          setUser(profile);
        }
      }))
      .catch(() => { if (mounted) { setAccessToken(null); setUser(null); } })
      .finally(() => { if (mounted) setLoading(false); });
    return () => { mounted = false; };
  }, []);

  const login = useCallback(async (email: string, password: string, expectedRole?: 'passenger' | 'driver' | 'admin') => {
    const tokens = await authService.login(email, password, expectedRole);
    await establish(tokens.access_token);
  }, [establish]);

  const register = useCallback(async (values: { full_name: string; email: string; phone_number: string; password: string }) => {
    await authService.register(values);
    await login(values.email, values.password);
  }, [login]);

  const logout = useCallback(async () => {
    await authService.logout();
    setAccessToken(null);
    setUser(null);
  }, []);

  const hasRole = useCallback((...roles: AuthUser['roles']) =>
    roles.length === 0 || roles.some((role) => user?.roles.includes(role)), [user]);
  const apiRequest = useCallback(<T,>(path: string, init?: RequestInit) => {
    if (!accessToken) return Promise.reject(new Error('Your session has expired. Please sign in again.'));
    return authService.authenticated<T>(accessToken, path, setAccessToken, init);
  }, [accessToken]);
  const apiBlob = useCallback((path: string) => {
    if (!accessToken) return Promise.reject(new Error('Your session has expired. Please sign in again.'));
    return authService.authenticatedBlob(accessToken, path, setAccessToken);
  }, [accessToken]);

  const value = useMemo(() => ({ user, accessToken, loading, login, register, logout, hasRole, apiRequest, apiBlob }),
    [user, accessToken, loading, login, register, logout, hasRole, apiRequest, apiBlob]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider.');
  return context;
}
