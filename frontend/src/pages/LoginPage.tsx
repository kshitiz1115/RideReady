import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';

export function LoginPage({ expectedRole }: { expectedRole?: 'passenger' | 'driver' | 'admin' } = {}) {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) || !password) {
      setError('Enter a valid email address and password.');
      return;
    }
    setBusy(true);
    try {
      await login(email.trim(), password, expectedRole);
      const destination = (location.state as { from?: string } | null)?.from ?? '/dashboard';
      navigate(destination, { replace: true });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to sign in. Please try again.');
    } finally { setBusy(false); }
  }

  return (
    <section className="auth-page section-wrap" aria-labelledby="login-title">
      <div className="auth-card">
        <p className="eyebrow">WELCOME BACK</p>
        <h1 id="login-title">Sign in to your space.</h1>
        <p className="auth-intro">Your mobility preferences and plans are ready when you are.</p>
        <form onSubmit={submit} noValidate>
          <label htmlFor="login-email">Email</label>
          <input id="login-email" name="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
          <label htmlFor="login-password">Password</label>
          <div className="password-field">
            <input id="login-password" name="password" type={visible ? 'text' : 'password'} autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
            <button type="button" className="password-toggle" aria-label={visible ? 'Hide password' : 'Show password'} aria-pressed={visible} onClick={() => setVisible((value) => !value)}>{visible ? 'Hide' : 'Show'}</button>
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="button button-primary auth-submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}<span aria-hidden="true">→</span></button>
        </form>
        <p className="auth-switch">New to RideReady? <Link to={expectedRole === 'driver' ? '/driver/register' : expectedRole === 'passenger' ? '/passenger/register' : '/choose-role'}>Create an account</Link></p>
      </div>
    </section>
  );
}
