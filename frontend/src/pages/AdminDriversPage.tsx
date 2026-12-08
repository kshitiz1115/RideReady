import { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../auth/AuthContext';

type Application = {
  profile: { id: string; legal_name: string | null; address: string | null; date_of_birth: string | null; licence_number: string; licence_issuing_country: string; licence_expiry: string; years_experience: number | null; emergency_contact_name: string | null; emergency_contact_phone: string | null; verification_status: string; background_status: string; review_feedback: string | null };
  email: string; phone_number: string | null;
  documents: { id: string; document_type: string; status: string; review_reason: string | null; file_size: number }[];
  vehicles: { id: string; registration_number: string; registration_region: string; make: string; model: string; verification_status: string; review_feedback: string | null; capabilities: string[] }[];
  audit_history: { id: string; action: string; details: string | null; created_at: string; actor_user_id: string | null }[];
};

export function AdminDriversPage() {
  const { apiRequest, apiBlob } = useAuth();
  const [applications, setApplications] = useState<Application[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [reason, setReason] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState('');
  const busyLock = useRef(false);

  const reload = useCallback(async () => {
    setError('');
    try { setApplications(await apiRequest<Application[]>('admin/drivers')); return true; }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Applications could not be loaded.'); return false; }
    finally { setLoading(false); }
  }, [apiRequest]);

  useEffect(() => { void reload(); }, [reload]);

  async function review(path: string, payload: object, id: string, confirmation = 'Confirm this review action?') {
    if (busyLock.current || !window.confirm(confirmation)) return;
    busyLock.current = true;
    setBusyId(id); setError(''); setFeedback('');
    try {
      await apiRequest(path, { method: 'POST', body: JSON.stringify(payload) });
      if (await reload()) setFeedback('Review decision saved.');
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Review action could not be completed.'); }
    finally { setBusyId(''); busyLock.current = false; }
  }

  function hasReviewReason(profileId: string): boolean {
    if (reason[profileId]?.trim()) return true;
    setError('Add a clear review reason before rejecting or suspending an application, document, or vehicle.');
    return false;
  }

  async function download(documentId: string) {
    if (busyLock.current) return;
    busyLock.current = true;
    setBusyId(documentId); setError(''); setFeedback('');
    try {
      const blob = await apiBlob(`admin/documents/${documentId}/content`);
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement('a'); link.href = objectUrl; link.download = `verification-${documentId}`; link.click();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      setFeedback('Document download started.');
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Document could not be downloaded.'); }
    finally { setBusyId(''); busyLock.current = false; }
  }

  return <section className="section-wrap driver-portal" aria-labelledby="admin-driver-title">
    <header className="driver-page-heading"><p className="eyebrow">OPERATIONS CONSOLE</p><h1 id="admin-driver-title">Driver &amp; vehicle review</h1><p>Review applications and submitted evidence. Government verification is not performed by this system.</p></header>
    {error && <p className="form-error" role="alert">{error}</p>}
    {feedback && <p className="driver-success" role="status">{feedback}</p>}
    {loading ? <p role="status">Loading applications…</p> : applications.length === 0 ? <article className="driver-panel"><h2>No driver applications</h2><p>New applications will appear here.</p></article> : applications.map(({ profile, email, phone_number, documents, vehicles, audit_history }) => <article className="driver-panel admin-driver-card" key={profile.id}>
      <div className="driver-panel-title"><div><p className="eyebrow">{profile.id}</p><h2>{profile.legal_name ?? 'Driver applicant'}</h2></div><span className="status-pill">{profile.verification_status.replaceAll('_', ' ')}</span></div>
      <section className="admin-subsection" aria-labelledby={`driver-information-${profile.id}`}><h3 id={`driver-information-${profile.id}`}>Driver information</h3>
        <div className="admin-driver-facts"><p><strong>Account:</strong> {email} · {phone_number ?? 'No phone on account'}</p><p><strong>Address:</strong> {profile.address ?? 'Not provided'}</p><p><strong>Date of birth:</strong> {profile.date_of_birth ?? 'Not provided'}</p><p><strong>Licence:</strong> {profile.licence_number} ({profile.licence_issuing_country}), expires {profile.licence_expiry}</p><p><strong>Emergency contact:</strong> {profile.emergency_contact_name ?? 'Not provided'} · {profile.emergency_contact_phone ?? 'Not provided'}</p><p><strong>Experience:</strong> {profile.years_experience ?? 'Not provided'} years · <strong>Background:</strong> {profile.background_status.replaceAll('_', ' ')}</p>{profile.review_feedback && <p><strong>Last feedback:</strong> {profile.review_feedback}</p>}</div>
      </section>
      <label className="admin-reason">Decision feedback<input placeholder="Required for rejection or suspension" value={reason[profile.id] ?? ''} onChange={(event) => setReason((current) => ({ ...current, [profile.id]: event.target.value }))} maxLength={1000} /></label>
      <div className="admin-review-actions">
        <button type="button" className="button button-secondary" disabled={Boolean(busyId)} onClick={() => void review(`admin/drivers/${profile.id}/review`, { verification_status: 'under_review', background_status: profile.background_status, reason: reason[profile.id] || null }, profile.id, 'Mark this driver application as under review?')}>Mark under review</button>
        <button type="button" className="button button-primary" disabled={Boolean(busyId)} onClick={() => void review(`admin/drivers/${profile.id}/review`, { verification_status: 'verified', background_status: 'cleared', reason: reason[profile.id] || null }, profile.id, 'Approve this driver? This records an admin review decision; it does not perform an external identity or background check.')}>Approve driver</button>
        <button type="button" className="button button-secondary" disabled={Boolean(busyId)} onClick={() => { if (hasReviewReason(profile.id)) void review(`admin/drivers/${profile.id}/review`, { verification_status: 'rejected', background_status: 'review_required', reason: reason[profile.id]?.trim() ?? '' }, profile.id, 'Reject this driver application?'); }}>Reject</button>
        {profile.verification_status !== 'suspended' ? <button type="button" className="button button-secondary" disabled={Boolean(busyId)} onClick={() => { if (hasReviewReason(profile.id)) void review(`admin/drivers/${profile.id}/review`, { verification_status: 'suspended', background_status: 'review_required', reason: reason[profile.id]?.trim() ?? '' }, profile.id, 'Suspend this driver?'); }}>Suspend</button> : <button type="button" className="button button-primary" disabled={Boolean(busyId)} onClick={() => void review(`admin/drivers/${profile.id}/review`, { verification_status: 'verified', background_status: 'cleared', reason: reason[profile.id] || null }, profile.id, 'Reactivate this driver? This records an admin review decision only.')}>Reactivate</button>}
      </div>
      <section className="admin-subsection"><h3>Submitted documents</h3>{documents.length ? documents.map((doc) => <div className="admin-item" key={doc.id}><span><strong>{doc.document_type.replaceAll('_', ' ')}</strong> · {doc.status} · {Math.ceil(doc.file_size / 1024)} KB{doc.review_reason && ` · ${doc.review_reason}`}</span><div className="admin-review-actions"><button className="text-link" onClick={() => void download(doc.id)} disabled={Boolean(busyId)}>Download privately</button><button className="text-link" onClick={() => void review(`admin/documents/${doc.id}/review`, { status: 'verified', reason: reason[profile.id] || null }, doc.id)} disabled={Boolean(busyId)}>Verify</button><button className="text-link" onClick={() => { if (hasReviewReason(profile.id)) void review(`admin/documents/${doc.id}/review`, { status: 'rejected', reason: reason[profile.id]?.trim() ?? '' }, doc.id); }} disabled={Boolean(busyId)}>Reject</button></div></div>) : <p>No documents submitted.</p>}</section>
      <section className="admin-subsection"><h3>Vehicles</h3>{vehicles.length ? vehicles.map((vehicle) => <div className="admin-item" key={vehicle.id}><span><strong>{vehicle.make} {vehicle.model}</strong> · {vehicle.registration_number} ({vehicle.registration_region}) · {vehicle.verification_status}{vehicle.capabilities.length ? ` · ${vehicle.capabilities.join(', ')}` : ''}</span><div className="admin-review-actions"><button className="text-link" onClick={() => void review(`admin/vehicles/${vehicle.id}/review`, { verification_status: 'verified' }, vehicle.id)} disabled={Boolean(busyId)}>Approve</button><button className="text-link" onClick={() => { if (hasReviewReason(profile.id)) void review(`admin/vehicles/${vehicle.id}/review`, { verification_status: 'rejected', reason: reason[profile.id]?.trim() ?? '' }, vehicle.id); }} disabled={Boolean(busyId)}>Reject</button></div>{vehicle.review_feedback && <p>{vehicle.review_feedback}</p>}</div>) : <p>No vehicles submitted.</p>}</section>
      <details className="admin-subsection"><summary>Audit history ({audit_history.length})</summary><ul className="driver-list">{audit_history.map((event) => <li key={event.id}><strong>{event.action}</strong><span>{new Date(event.created_at).toLocaleString()}</span>{event.details && <p>{event.details}</p>}</li>)}</ul></details>
    </article>)}
  </section>;
}
