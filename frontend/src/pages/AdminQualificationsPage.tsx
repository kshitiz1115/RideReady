import { useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext';

type Qualification = { id: string; driver_profile_id: string; qualification_type: string; description: string; status: string; expires_at: string | null; review_reason: string | null; reviewed_by_user_id: string | null; review_history: Array<{status: string; reason: string | null; reviewed_by_user_id: string; reviewed_at: string}> };

export function AdminQualificationsPage() {
  const { apiRequest } = useAuth();
  const [items, setItems] = useState<Qualification[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  async function reload() {
    try { setItems(await apiRequest<Qualification[]>('admin/qualifications')); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Qualifications could not be loaded.'); }
  }
  useEffect(() => { void reload(); }, [apiRequest]);

  async function review(id: string, status: 'verified' | 'rejected') {
    if (status === 'rejected' && !reasons[id]?.trim()) {
      setError('Provide a reason before rejecting a qualification.');
      return;
    }
    if (!window.confirm(status === 'verified' ? 'Verify this platform-reviewed qualification?' : 'Reject this qualification?')) return;
    setBusy(id); setError(''); setSuccess('');
    try {
      await apiRequest(`admin/qualifications/${id}/review`, {
        method: 'POST',
        body: JSON.stringify({ status, reason: status === 'rejected' ? reasons[id].trim() : null }),
      });
      setSuccess('Qualification decision saved.');
      await reload();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Qualification decision could not be saved.');
    } finally {
      setBusy('');
    }
  }

  return (
    <main className="section-wrap phase13-page">
      <header className="phase13-heading"><p className="eyebrow">ADMIN / QUALIFICATIONS</p><h1>Qualification review</h1><p>Approval records platform review only; it does not represent external medical certification.</p></header>
      {error && <p className="form-error" role="alert">{error}</p>}
      {success && <p className="phase13-success" role="status">{success}</p>}
      {items.length ? <div className="phase13-list">{items.map((item) => <article key={item.id}><div><strong>{item.qualification_type.replaceAll('_', ' ')}</strong><span className={`phase13-status status-${item.status}`}>{item.status.replaceAll('_', ' ')}</span></div><p>{item.description}</p><small>Driver profile {item.driver_profile_id}{item.expires_at ? ` · Expires ${item.expires_at}` : ' · No expiry'}</small>{item.review_reason && <p className="form-error">{item.review_reason}</p>}{item.review_history?.length ? <details><summary>Review history</summary>{item.review_history.map((entry, index) => <p key={`${entry.reviewed_at}-${index}`}><strong>{entry.status.replaceAll('_', ' ')}</strong>{entry.reason ? ` — ${entry.reason}` : ''}<br /><small>{new Date(entry.reviewed_at).toLocaleString()}</small></p>)}</details> : null}<label className="phase13-field">Rejection reason<input value={reasons[item.id] ?? ''} onChange={(event) => setReasons((current) => ({ ...current, [item.id]: event.target.value }))} maxLength={1000} /></label><div className="phase13-actions"><button className="button button-primary" type="button" disabled={Boolean(busy)} onClick={() => void review(item.id, 'verified')}>Verify</button><button className="button button-secondary" type="button" disabled={Boolean(busy)} onClick={() => void review(item.id, 'rejected')}>Reject</button></div></article>)}</div> : <section className="phase13-panel"><h2>No qualifications</h2><p className="phase13-muted">Submitted qualifications will appear here.</p></section>}
    </main>
  );
}
