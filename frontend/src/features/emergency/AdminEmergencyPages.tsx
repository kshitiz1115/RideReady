import { useRef, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiRequestError } from '../../lib/api';
import { useAdminEmergencyIncident, useAdminEmergencyIncidents, useAdminEmergencyStatus } from './api';
import type { EmergencyIncident, EmergencyStatus } from './types';
import './admin-emergency.css';

const PAGE_SIZE = 30;
const statuses: EmergencyStatus[] = ['active', 'acknowledged', 'resolved', 'false_alarm'];

function apiMessage(error: unknown) {
  if (error instanceof ApiRequestError) {
    const fieldDetail = Object.values(error.fields).filter(Boolean).join(' ');
    const withFields = (message: string) => fieldDetail ? `${message} ${fieldDetail}` : message;
    if (error.statusCode === 401) return 'Your session has expired. Sign in again to continue.';
    if (error.statusCode === 403) return 'Your account is not authorized to view emergency response records.';
    if (error.statusCode === 404) return withFields(error.message || 'This emergency incident was not found.');
    if (error.statusCode === 422 || error.statusCode === 409) return withFields(error.message || 'The emergency service rejected this status transition.');
    return withFields(error.message);
  }
  return error instanceof Error ? error.message : 'Emergency records could not be loaded. Please try again.';
}

function dateTime(value: string | null | undefined) {
  if (!value) return 'Not available';
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? 'Not available' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(parsed);
}

function idLabel(value: string | null | undefined) { return value ? `${value.slice(0, 8)}…` : 'Not available'; }
function statusLabel(value: string) { return value.replaceAll('_', ' '); }

function PageHeader({ title, titleId, children }: { title: string; titleId?: string; children: string }) {
  return <header className="emergency-admin-heading"><p className="eyebrow">ADMINISTRATION / SAFETY RESPONSE</p><h1 id={titleId}>{title}</h1><p>{children}</p></header>;
}

function Loading() { return <p className="emergency-admin-state" role="status">Loading emergency incidents…</p>; }
function ErrorState({ error, retry }: { error: unknown; retry: () => void }) {
  return <div className="emergency-admin-error" role="alert"><p>{apiMessage(error)}</p><button type="button" className="button button-secondary" onClick={retry}>Try again</button></div>;
}

function RideReference({ incident }: { incident: EmergencyIncident }) {
  return incident.ride_type && incident.ride_id
    ? <>{incident.ride_type === 'occurrence' ? 'Recurring occurrence' : 'Booking'} {idLabel(incident.ride_id)}</>
    : <>Ride not available</>;
}

function IncidentCard({ incident }: { incident: EmergencyIncident }) {
  return <article className="emergency-admin-card">
    <div className="emergency-admin-card-top"><div><p className="card-kicker">{incident.incident_type}</p><h2><Link to={`/admin/emergency/incidents/${encodeURIComponent(incident.id)}`}>{incident.incident_reference}</Link></h2></div><span className={`emergency-admin-status status-${incident.status}`}>{statusLabel(incident.status)}</span></div>
    <dl><div><dt>Reported</dt><dd><time dateTime={incident.created_at}>{dateTime(incident.created_at)}</time></dd></div><div><dt>Ride</dt><dd><RideReference incident={incident} /></dd></div>{incident.driver_profile_id && <div><dt>Assigned driver profile</dt><dd>{idLabel(incident.driver_profile_id)}</dd></div>}</dl>
    {incident.description && <p className="emergency-admin-description">{incident.description}</p>}
    <Link className="text-link" to={`/admin/emergency/incidents/${encodeURIComponent(incident.id)}`}>Review incident details <span aria-hidden="true">→</span></Link>
  </article>;
}

export function AdminEmergencyIncidentsPage() {
  const [status, setStatus] = useState('all');
  const [referenceDraft, setReferenceDraft] = useState('');
  const [reference, setReference] = useState('');
  const [offset, setOffset] = useState(0);
  const incidents = useAdminEmergencyIncidents(status, reference, offset);

  function search(event: FormEvent) {
    event.preventDefault();
    const value = referenceDraft.trim();
    if (value && value.length < 4) return;
    setReference(value);
    setOffset(0);
  }

  return <section className="emergency-admin-page section-wrap" aria-labelledby="emergency-admin-title">
    <PageHeader title="Emergency response" titleId="emergency-admin-title">Review in-app emergency incidents and their recorded status transitions. This dashboard does not contact external emergency services.</PageHeader>
    <form className="emergency-admin-filters" onSubmit={search}>
      <label htmlFor="emergency-reference">Incident reference (exact)<input id="emergency-reference" value={referenceDraft} onChange={(event) => setReferenceDraft(event.target.value)} placeholder="SOS-…" /></label>
      <label htmlFor="emergency-status">Status<select id="emergency-status" value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}><option value="all">All statuses</option>{statuses.map((value) => <option key={value} value={value}>{statusLabel(value)}</option>)}</select></label>
      <button className="button button-primary" type="submit">Search incidents</button>
      {referenceDraft.trim().length > 0 && referenceDraft.trim().length < 4 && <span className="emergency-admin-validation" role="status">Enter at least four characters.</span>}
    </form>
    {incidents.isLoading ? <Loading /> : incidents.isError ? <ErrorState error={incidents.error} retry={() => void incidents.refetch()} /> : <>
      {incidents.data?.items.length ? <div className="emergency-admin-list">{incidents.data.items.map((incident) => <IncidentCard key={incident.id} incident={incident} />)}</div> : <div className="emergency-admin-empty"><h2>No matching incidents</h2><p>There are no incidents for the current status and reference filters.</p></div>}
      <nav className="emergency-admin-pagination" aria-label="Emergency incidents pagination"><span>{incidents.data?.total ?? 0} matching incident(s) · page {Math.floor(offset / PAGE_SIZE) + 1}</span><button type="button" className="button button-secondary" disabled={offset === 0 || incidents.isFetching} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</button><button type="button" className="button button-secondary" disabled={!incidents.data || offset + PAGE_SIZE >= incidents.data.total || incidents.isFetching} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button></nav>
    </>}
  </section>;
}

function IncidentHistory({ incident }: { incident: EmergencyIncident }) {
  if (!incident.status_history.length) return <div className="emergency-admin-empty"><h2>No status history recorded</h2><p>Existing incidents may predate status history tracking; no events are synthesized.</p></div>;
  return <ol className="emergency-admin-history">{incident.status_history.map((event, index) => <li key={`${event.created_at}-${event.status}-${index}`}><div><strong>{event.previous_status ? `${statusLabel(event.previous_status)} → ` : ''}{statusLabel(event.status)}</strong><time dateTime={event.created_at}>{dateTime(event.created_at)}</time></div><dl><div><dt>Actor</dt><dd>{event.actor_user_id ? idLabel(event.actor_user_id) : 'System'}</dd></div><div><dt>Reason</dt><dd>{event.reason || 'No reason recorded'}</dd></div></dl></li>)}</ol>;
}

export function AdminEmergencyIncidentDetailsPage() {
  const { incidentId = '' } = useParams();
  const incidentQuery = useAdminEmergencyIncident(incidentId);
  const transition = useAdminEmergencyStatus();
  const [reason, setReason] = useState('');
  const [confirmResolve, setConfirmResolve] = useState(false);
  const inFlight = useRef(false);

  async function acknowledge() {
    if (inFlight.current) return;
    inFlight.current = true;
    try { await transition.mutateAsync({ id: incidentId, status: 'acknowledged' }); }
    catch { /* Mutation error is rendered below. */ }
    finally { inFlight.current = false; }
  }
  async function resolve() {
    const resolutionReason = reason.trim();
    if (!resolutionReason || inFlight.current) return;
    inFlight.current = true;
    try {
      await transition.mutateAsync({ id: incidentId, status: 'resolved', reason: resolutionReason });
      setConfirmResolve(false);
      setReason('');
    } catch { /* Mutation error stays in the confirmation dialog. */ }
    finally { inFlight.current = false; }
  }

  if (incidentQuery.isLoading) return <section className="emergency-admin-page section-wrap"><Loading /></section>;
  if (incidentQuery.isError) return <section className="emergency-admin-page section-wrap"><ErrorState error={incidentQuery.error} retry={() => void incidentQuery.refetch()} /></section>;
  const incident = incidentQuery.data;
  if (!incident) return <section className="emergency-admin-page section-wrap"><div className="emergency-admin-empty"><h1>Incident unavailable</h1><p>No incident details were returned.</p><Link to="/admin/emergency/incidents">Back to incidents</Link></div></section>;
  const canResolve = ['active', 'acknowledged'].includes(incident.status);

  return <section className="emergency-admin-page section-wrap" aria-labelledby="emergency-detail-title">
    <Link className="text-link" to="/admin/emergency/incidents">← Back to incidents</Link>
    <PageHeader title={`Incident ${incident.incident_reference}`} titleId="emergency-detail-title">Review available incident data and backend-recorded status history.</PageHeader>
    {transition.isError && !confirmResolve && <div className="emergency-admin-error" role="alert"><p>{apiMessage(transition.error)}</p><button type="button" className="button button-secondary" onClick={() => transition.reset()}>Dismiss</button></div>}
    <article className="emergency-admin-card emergency-admin-detail">
      <div className="emergency-admin-card-top"><div><p className="card-kicker">{incident.incident_type}</p><h2>Incident details</h2></div><span className={`emergency-admin-status status-${incident.status}`}>{statusLabel(incident.status)}</span></div>
      <dl><div><dt>Reference</dt><dd>{incident.incident_reference}</dd></div><div><dt>Created</dt><dd><time dateTime={incident.created_at}>{dateTime(incident.created_at)}</time></dd></div><div><dt>Occurred</dt><dd><time dateTime={incident.occurred_at}>{dateTime(incident.occurred_at)}</time></dd></div><div><dt>Related ride</dt><dd><RideReference incident={incident} /></dd></div><div><dt>Passenger</dt><dd>Passenger identity is not returned by this API.</dd></div><div><dt>Assigned driver profile</dt><dd>{incident.driver_profile_id ? idLabel(incident.driver_profile_id) : 'Not assigned or not available'}</dd></div></dl>
      <p><strong>Description:</strong> {incident.description || 'No description supplied.'}</p>
      {typeof incident.latitude === 'number' && typeof incident.longitude === 'number' && <div className="emergency-admin-location"><h3>Reported coordinates</h3><p>{incident.latitude.toFixed(6)}, {incident.longitude.toFixed(6)}</p><small>Coordinates supplied with the incident; this is not live GPS tracking.</small></div>}
      {(incident.status === 'active') && <button type="button" className="button button-secondary" disabled={transition.isPending} onClick={() => void acknowledge()}>{transition.isPending ? 'Updating…' : 'Acknowledge incident'}</button>}
      {canResolve && <div className="emergency-admin-actions"><label htmlFor="resolution-reason">Resolution reason (required)<textarea id="resolution-reason" maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /></label><button type="button" className="button button-primary" disabled={!reason.trim() || transition.isPending} onClick={() => setConfirmResolve(true)}>Resolve incident</button></div>}
    </article>
    <section className="emergency-admin-history-section"><h2>Status transition history</h2><IncidentHistory incident={incident} /></section>
    {confirmResolve && <div className="emergency-admin-dialog-backdrop"><section className="emergency-admin-dialog" role="alertdialog" aria-modal="true" aria-labelledby="resolve-confirm-title" aria-describedby="resolve-confirm-detail"><h2 id="resolve-confirm-title">Resolve this incident?</h2><p id="resolve-confirm-detail">This records a resolution event with the reason provided. It does not notify or contact external emergency services.</p><p><strong>Reason:</strong> {reason.trim()}</p>{transition.isError && <div className="emergency-admin-error" role="alert"><p>{apiMessage(transition.error)}</p></div>}<div><button type="button" className="button button-secondary" disabled={transition.isPending} onClick={() => { setConfirmResolve(false); transition.reset(); }}>Go back</button><button type="button" className="button button-primary" disabled={transition.isPending || !reason.trim()} onClick={() => void resolve()}>{transition.isPending ? 'Resolving…' : 'Confirm resolution'}</button></div></section></div>}
  </section>;
}
