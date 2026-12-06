import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import type { UserRole } from '../auth/types';

export function ProtectedRoute({ roles }: { roles?: UserRole[] }) {
  const { user, loading, hasRole } = useAuth();
  const location = useLocation();
  if (loading) return <p className="auth-loading" role="status">Checking your session…</p>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (roles && !hasRole(...roles)) return <Navigate to="/dashboard" replace />;
  return <Outlet />;
}
