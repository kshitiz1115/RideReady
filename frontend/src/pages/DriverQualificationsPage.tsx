import { useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext';

type Qualification = { id: string; qualification_type: string; description: string; status: string; verified_at: string | null; expires_at: string | null; review_reason: string | null; review_history: Array<{status: string; reason: string | null; reviewed_at: string}> };

const types = [
  ['wheelchair_assistance', 'Wheelchair assistance'],
  ['transfer_assistance', 'Transfer assistance'],
  ['visual_assistance', 'Visual assistance'],
  ['hearing_assistance', 'Hearing assistance'],
  ['assisted_entry', 'Assisted entry'],
  ['service_animal', 'Service animal accommodation'],
  ['senior_friendly_assistance', 'Senior-friendly assistance'],
] as const;

export function DriverQualificationsPage() {
  const { apiRequest } = useAuth();
  const [items, setItems] = useState<Qualification[]>([]);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [busy, setBusy] = useState(false);

  async function reload() {
    try { setItems(await apiRequest<Qualification[]>('drivers/me/qualifications')); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Qualifications could not be loaded.'); }
  }
  useEffect(() => { void reload(); }, [apiRequest]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(''); setSuccess('');
    const form = new FormData(event.currentTarget);
    try {
      await apiRequest<Qualification>('drivers/me/qualifications', {
        method: 'POST',
        body: JSON.stringify({
          qualification_type: String(form.get('qualification_type')),
          description: String(form.get('description')).trim(),
          expires_at: String(form.get('expires_at') || '') || null,
        }),
      });
      event.currentTarget.reset();
      setSuccess('Qualification submitted for administrator review.');
      await reload();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Qualification could not be submitted.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="section-wrap phase13-page">
      <header className="phase13-heading"><p className="eyebrow">DRIVER QUALIFICATIONS</p><h1>Verified assistance capabilities</h1><p>Submit practical assistance qualifications for administrator review. RideReady does not claim external certification.</p></header>
      <form className="phase13-panel" onSubmit={submit}>
        <label className="phase13-field">Qualification type<select name="qualification_type" required>{types.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="phase13-field">Description<textarea name="description" required minLength={3} maxLength={500} placeholder="Describe the assistance capability you can provide." /></label>
        <label className="phase13-field">Expiry date, if applicable<input name="expires_at" type="date" /></label>
        {error && <p className="form-error" role="alert">{error}</p>}
        {success && <p className="phase13-success" role="status">{success}</p>}
        <button className="button button-primary" type="submit" disabled={busy}>{busy ? 'Submitting…' : 'Submit qualification'}</button>
      </form>
      <section className="phase13-panel">
        <h2>Your qualifications</h2>
        {items.length ? <div className="phase13-list">{items.map((item) => <article key={item.id}><div><strong>{item.qualification_type.replaceAll('_', ' ')}</strong><span className={`phase13-status status-${item.status}`}>{item.status.replaceAll('_', ' ')}</span></div><p>{item.description}</p>{item.review_reason && <p className="form-error">{item.review_reason}</p>}<small>{item.expires_at ? `Expires ${item.expires_at}` : 'No expiry date'}{item.verified_at ? ` · Reviewed ${new Date(item.verified_at).toLocaleDateString()}` : ''}</small>{item.review_history?.length ? <details><summary>Review history</summary>{item.review_history.map((entry, index) => <p key={`${entry.reviewed_at}-${index}`}><strong>{entry.status.replaceAll('_', ' ')}</strong>{entry.reason ? ` — ${entry.reason}` : ''}<br /><small>{new Date(entry.reviewed_at).toLocaleString()}</small></p>)}</details> : null}</article>)}</div> : <p className="phase13-muted">No qualifications submitted.</p>}
      </section>
    </main>
  );
}
