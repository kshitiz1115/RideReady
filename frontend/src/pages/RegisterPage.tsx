import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { ApiRequestError } from '../lib/api';

export function RegisterPage({ role = 'passenger' }: { role?: 'passenger' | 'driver' } = {}) {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const passwordIsValid = password.length >= 12 && /[a-z]/.test(password) && /[A-Z]/.test(password) && /\d/.test(password) && /[^A-Za-z0-9]/.test(password);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setFieldErrors({});
    if (!fullName.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Enter your name and a valid email address.'); return;
    }
    if (!/^\+[1-9]\d{7,14}$/.test(phone.replace(/[\s()-]/g, ''))) {
      setError('Enter a valid phone number in international format, such as +14155550100.'); return;
    }
    if (!passwordIsValid) { setError('Use at least 12 characters with upper and lowercase letters, a number, and a symbol.'); return; }
    if (password !== confirmPassword) { setError('Passwords do not match.'); return; }
    setBusy(true);
    try {
      await register({ full_name: fullName.trim(), email: email.trim(), phone_number: phone.trim(), password });
      navigate(role === 'driver' ? '/driver' : '/dashboard', { replace: true });
    } catch (cause) {
      if (cause instanceof ApiRequestError && Object.keys(cause.fields).length > 0) {
        setFieldErrors(cause.fields);
        setError(cause.message);
      } else {
        setError(cause instanceof Error ? cause.message : 'Unable to create your account. Please try again.');
      }
    } finally { setBusy(false); }
  }

  return (
    <section className="auth-page section-wrap" aria-labelledby="register-title">
      <div className="auth-card auth-card-wide">
        <p className="eyebrow">{role === 'driver' ? 'DRIVER APPLICATION' : 'YOUR JOURNEY STARTS HERE'}</p>
        <h1 id="register-title">{role === 'driver' ? 'Apply to drive with RideReady.' : 'Create your passenger account.'}</h1>
        <p className="auth-intro">{role === 'driver' ? 'Create an account, then complete licence, document and vehicle verification.' : 'A personal mobility space, shaped around you.'}</p>
        <form onSubmit={submit} noValidate>
          <label htmlFor="register-name">Full name</label>
          <input id="register-name" name="name" autoComplete="name" required minLength={1} maxLength={160} value={fullName} onChange={(event) => setFullName(event.target.value)} />
          <label htmlFor="register-email">Email</label>
          <input id="register-email" name="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
          <label htmlFor="register-phone">Phone number</label>
          <input id="register-phone" name="phone" type="tel" autoComplete="tel" placeholder="+1 415 555 0100" required value={phone} onChange={(event) => setPhone(event.target.value)} aria-invalid={Boolean(fieldErrors.phone_number)} aria-describedby={fieldErrors.phone_number ? 'register-phone-error' : undefined} />
          {fieldErrors.phone_number && <small id="register-phone-error" className="form-error">{fieldErrors.phone_number}</small>}
          <label htmlFor="register-password">Password</label>
          <div className="password-field">
            <input id="register-password" name="password" type={visible ? 'text' : 'password'} autoComplete="new-password" required value={password} onChange={(event) => setPassword(event.target.value)} aria-describedby="password-hint" />
            <button type="button" className="password-toggle" aria-label={visible ? 'Hide password' : 'Show password'} aria-pressed={visible} onClick={() => setVisible((value) => !value)}>{visible ? 'Hide' : 'Show'}</button>
          </div>
          <small id="password-hint" className="field-hint">At least 12 characters, including uppercase, lowercase, a number, and a symbol.</small>
          <label htmlFor="register-confirm">Confirm password</label>
          <input id="register-confirm" name="confirm-password" type={visible ? 'text' : 'password'} autoComplete="new-password" required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} />
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="button button-primary auth-submit" disabled={busy}>{busy ? 'Creating account…' : 'Create passenger account'}<span aria-hidden="true">→</span></button>
        </form>
        <p className="auth-switch">Already have an account? <Link to={role === 'driver' ? '/driver/login' : '/passenger/login'}>Sign in</Link></p>
      </div>
    </section>
  );
}
