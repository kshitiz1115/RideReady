import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { ApiRequestError } from '../../lib/api';
import {
  useDriverAssignments, useDriverOffers, useDriverProfile,
  useDriverVehicles, useRespondToOffer, useSetDriverAvailability,
} from './api';
import { weekdayNames, type DriverAssignment, type DriverProfile, type DriverVehicle } from './types';

function errorText(error: unknown) {
  if (error instanceof ApiRequestError) {
    if (error.statusCode === 401) return 'Your session has expired. Sign in again to continue.';
    if (error.statusCode === 403) return 'Your driver account is not authorized for this action.';
    if (error.statusCode === 422) return error.message || 'Some details were not accepted. Review the request and try again.';
  }
  return error instanceof Error ? error.message : 'MobilityMate could not load this information. Please try again.';
}

function Loading({ label }: { label: string }) {
  return <p className="driver-portal-state" role="status" aria-label={label}>Loading {label.toLowerCase()}…</p>;
}

function QueryError({ error, retry }: { error: unknown; retry: () => void }) {
  return <div className="driver-feedback" role="alert"><p>{errorText(error)}</p><button className="button button-secondary" type="button" onClick={retry}>Try again</button></div>;
}

function Restricted({ profile }: { profile: DriverProfile }) {
  const approved = profile.verification_status === 'verified' && profile.background_status === 'cleared';
  if (approved) return null;
  const status = profile.verification_status.replaceAll('_', ' ');
  const background = profile.background_status.replaceAll('_', ' ');
  return <section className="driver-panel driver-restricted" aria-labelledby="driver-restricted-heading">
    <p className="card-kicker">ACCOUNT REVIEW</p>
    <h2 id="driver-restricted-heading">Driver features are restricted</h2>
    <p>Your verification is <strong>{status}</strong> and background review is <strong>{background}</strong>. Ride offers and availability are enabled only after approval.</p>
    {profile.review_feedback && <p className="driver-feedback">Review feedback: {profile.review_feedback}</p>}
    <Link className="button button-primary" to="/driver">View driver application</Link>
  </section>;
}

function VehicleLabel({ vehicleId, vehicles }: { vehicleId: string; vehicles: DriverVehicle[] }) {
  const vehicle = vehicles.find((candidate) => candidate.id === vehicleId);
  return <>{vehicle ? `${vehicle.make} ${vehicle.model} · ${vehicle.registration_number}` : 'Vehicle details unavailable'}</>;
}

function AssignmentReference({ item }: { item: DriverAssignment }) {
  const short = (id: string) => id.length > 12 ? id.slice(0, 8) : id;
  return <>{item.booking_id ? `Booking ${short(item.booking_id)}` : item.ride_occurrence_id ? `Occurrence ${short(item.ride_occurrence_id)}` : 'Ride reference unavailable'}</>;
}

function AssignmentCard({ item, vehicles }: { item: DriverAssignment; vehicles: DriverVehicle[] }) {
  return <article className="driver-portal-card">
    <div className="driver-card-heading"><div><p className="card-kicker">{item.status === 'offered' ? 'RIDE OFFER' : 'ASSIGNMENT'}</p><h3><AssignmentReference item={item} /></h3></div><span className={`driver-status status-${item.status}`}>{item.status.replaceAll('_', ' ')}</span></div>
    <dl className="driver-card-facts">
      <div><dt>Scheduled</dt><dd><time dateTime={item.starts_at}>{new Date(item.starts_at).toLocaleString()}</time></dd></div>
      <div><dt>Ends</dt><dd><time dateTime={item.ends_at}>{new Date(item.ends_at).toLocaleString()}</time></dd></div>
      <div><dt>Vehicle</dt><dd><VehicleLabel vehicleId={item.vehicle_id} vehicles={vehicles} /></dd></div>
      <div><dt>Reference</dt><dd>{item.id.slice(0, 8)}</dd></div>
    </dl>
    <Link className="text-link" to={`/driver/assignments/${encodeURIComponent(item.id)}`}>View assignment details <span aria-hidden="true">→</span></Link>
  </article>;
}

export function DriverDashboardPage() {
  const { user } = useAuth();
  const profile = useDriverProfile();
  const offers = useDriverOffers();
  const assignments = useDriverAssignments();
  const vehicles = useDriverVehicles();
  const availability = useSetDriverAvailability();
  const [feedback, setFeedback] = useState('');
  const allLoading = profile.isLoading || offers.isLoading || assignments.isLoading || vehicles.isLoading;
  if (allLoading) return <main className="section-wrap driver-portal"><Loading label="Driver dashboard" /></main>;
  if (profile.isError) return <main className="section-wrap driver-portal"><QueryError error={profile.error} retry={() => void profile.refetch()} /></main>;
  const driverProfile = profile.data;
  if (!driverProfile) return <main className="section-wrap driver-portal"><Loading label="Driver profile" /></main>;
  const verified = driverProfile.verification_status === 'verified' && driverProfile.background_status === 'cleared';
  const hasError = offers.isError || assignments.isError || vehicles.isError;
  return <main className="section-wrap driver-portal driver-workspace">
    <header className="driver-page-heading"><p className="eyebrow">DRIVER PORTAL</p><h1>Good to see you, {profile.data.legal_name || user?.full_name || 'Driver'}.</h1><p>Your ride offers, availability and upcoming work—in one place.</p></header>
    {hasError && <QueryError error={offers.error ?? assignments.error ?? vehicles.error} retry={() => { void offers.refetch(); void assignments.refetch(); void vehicles.refetch(); }} />}
    <Restricted profile={profile.data} />
    {feedback && <p role="status" className="driver-success">{feedback}</p>}
    <div className="driver-work-grid">
      <section className="driver-panel driver-summary-card"><p className="card-kicker">VERIFICATION</p><h2>{driverProfile.verification_status.replaceAll('_', ' ')}</h2><p>Background review: {driverProfile.background_status.replaceAll('_', ' ')}</p>{driverProfile.review_feedback && <p className="driver-feedback">{driverProfile.review_feedback}</p>}</section>
      <section className="driver-panel driver-summary-card"><p className="card-kicker">VEHICLES</p><h2>{vehicles.data?.length ?? 0} registered</h2><p>{vehicles.data?.filter((item) => item.verification_status === 'verified').length ?? 0} verified for service</p><Link className="text-link" to="/driver">Manage vehicles <span aria-hidden="true">→</span></Link></section>
      <section className="driver-panel driver-summary-card"><p className="card-kicker">INCOMING OFFERS</p><h2>{offers.data?.length ?? 0} active</h2><p>Offers are shown until their response deadline.</p><Link className="text-link" to="/driver/offers">Review ride offers <span aria-hidden="true">→</span></Link></section>
      <section className="driver-panel driver-summary-card"><p className="card-kicker">RIDE SAFETY</p><h2>Emergency incidents</h2><p>Review incidents associated with rides assigned to you.</p><Link className="text-link" to="/driver/emergency-incidents">View ride incidents <span aria-hidden="true">→</span></Link></section>
      <section className="driver-panel driver-summary-card driver-availability-card"><p className="card-kicker">AVAILABILITY</p><h2>{driverProfile.is_available ? 'Available' : 'Unavailable'}</h2><p>{verified ? 'Your availability controls whether you can be considered for new rides.' : 'Approval is required before you can change availability.'}</p><button className="button button-primary" type="button" disabled={!verified || availability.isPending} onClick={() => { setFeedback(''); availability.mutate(!driverProfile.is_available, { onSuccess: (result) => setFeedback(`Availability updated: ${result.is_available ? 'available' : 'unavailable'}.`), onError: (error) => setFeedback(errorText(error)) }); }}>{availability.isPending ? 'Updating…' : driverProfile.is_available ? 'Go unavailable' : 'Go available'}</button>{availability.isError && <p role="alert">{errorText(availability.error)}</p>}</section>
    </div>
    <section className="driver-panel"><div className="driver-panel-title"><div><p className="card-kicker">WORKING HOURS</p><h2>Availability schedule</h2></div></div>
      {driverProfile.availability_schedules.length ? <><ul className="driver-schedule-list">{driverProfile.availability_schedules.map((schedule, index) => <li key={schedule.id ?? `${schedule.weekday}-${index}`}><strong>{weekdayNames[schedule.weekday] ?? 'Day'}</strong><span>{schedule.start_time.slice(0, 5)}–{schedule.end_time.slice(0, 5)}</span></li>)}</ul><p className="driver-meta">The current driver profile response does not include the schedule timezone.</p></> : <p>No weekly hours are configured. Contact operations to update your schedule.</p>}
    </section>
    <section className="driver-panel"><div className="driver-panel-title"><div><p className="card-kicker">UP NEXT</p><h2>Upcoming assignments</h2></div><Link className="text-link" to="/driver/assignments">All assignments <span aria-hidden="true">→</span></Link></div>
      {assignments.data?.length ? <div className="driver-cards">{assignments.data.slice(0, 3).map((item) => <AssignmentCard key={item.id} item={item} vehicles={vehicles.data ?? []} />)}</div> : <p>No accepted upcoming assignments. New assignments appear here after you accept an offer.</p>}
    </section>
    <p className="driver-meta">The current API does not provide completed/rejected assignment history or passenger journey/accessibility details in driver assignment responses.</p>
  </main>;
}

export function DriverOffersPage() {
  const offers = useDriverOffers();
  const vehicles = useDriverVehicles();
  const response = useRespondToOffer();
  const [selected, setSelected] = useState<DriverAssignment | null>(null);
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState('');
  const [now, setNow] = useState(Date.now());
  const responseLock = useRef(false);
  useEffect(() => { const timer = window.setInterval(() => setNow(Date.now()), 30_000); return () => window.clearInterval(timer); }, []);
  if (offers.isLoading || vehicles.isLoading) return <main className="section-wrap driver-portal"><Loading label="Ride offers" /></main>;
  if (offers.isError || vehicles.isError) return <main className="section-wrap driver-portal"><QueryError error={offers.error ?? vehicles.error} retry={() => { void offers.refetch(); void vehicles.refetch(); }} /></main>;
  const offerData = offers.data ?? [];
  const vehicleData = vehicles.data ?? [];
  const activeOffers = offerData.filter((item) => !item.offer_expires_at || new Date(item.offer_expires_at).getTime() > now);
  const expiredOnPage = offerData.length - activeOffers.length;
  async function respondToOffer(item: DriverAssignment, action: 'accept' | 'reject', rejectionReason?: string) {
    if (responseLock.current) return;
    responseLock.current = true;
    setMessage('');
    try {
      await response.mutateAsync({ id: item.id, action, ...(rejectionReason ? { reason: rejectionReason } : {}) });
      setSelected(null);
      setMessage(action === 'accept' ? 'Offer accepted. It is now listed under your upcoming assignments.' : 'Offer rejected.');
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      responseLock.current = false;
    }
  }
  return <main className="section-wrap driver-portal driver-workspace">
    <header className="driver-page-heading"><p className="eyebrow">DRIVER PORTAL / OFFERS</p><h1>Ride offers</h1><p>Review the assignment window and respond before the offer expires.</p></header>
    {message && <p className={response.isError ? 'driver-feedback' : 'driver-success'} role={response.isError ? 'alert' : 'status'}>{message}</p>}
    {expiredOnPage > 0 && <p className="driver-feedback" role="status">{expiredOnPage} offer{expiredOnPage === 1 ? '' : 's'} expired while this page was open. Refresh to update the list.</p>}
    {!activeOffers.length ? <section className="driver-panel driver-empty"><h2>No active offers</h2><p>Offers assigned to your account will appear here. Expired offers are no longer returned by the current API.</p><button type="button" className="button button-secondary" onClick={() => void offers.refetch()}>Refresh offers</button></section> : <div className="driver-cards">{activeOffers.map((item) => {
      const remaining = item.offer_expires_at ? Math.max(0, new Date(item.offer_expires_at).getTime() - now) : null;
      const expiry = remaining === null ? 'No expiry supplied' : remaining === 0 ? 'Expired' : `Expires in ${Math.max(1, Math.ceil(remaining / 60_000))} min`;
      return <article key={item.id} className="driver-portal-card driver-offer-card"><div className="driver-card-heading"><div><p className="card-kicker">OFFER · {item.id.slice(0, 8)}</p><h2><AssignmentReference item={item} /></h2></div><span className={`driver-status ${remaining === 0 ? 'status-expired' : 'status-offered'}`}>{remaining === 0 ? 'expired' : 'offered'}</span></div>
        <dl className="driver-card-facts"><div><dt>Scheduled start · your local time</dt><dd><time dateTime={item.starts_at}>{new Date(item.starts_at).toLocaleString()}</time></dd></div><div><dt>Scheduled end · your local time</dt><dd><time dateTime={item.ends_at}>{new Date(item.ends_at).toLocaleString()}</time></dd></div><div><dt>Response deadline</dt><dd>{item.offer_expires_at ? <><time dateTime={item.offer_expires_at}>{new Date(item.offer_expires_at).toLocaleString()}</time><small>{expiry} · your local time</small></> : expiry}</dd></div><div><dt>Vehicle</dt><dd><VehicleLabel vehicleId={item.vehicle_id} vehicles={vehicleData} /></dd></div></dl>
        <section className="driver-offer-details" aria-labelledby={`offer-details-${item.id}`}>
          <h3 id={`offer-details-${item.id}`}>Passenger and journey details</h3>
          <dl><div><dt>Pickup</dt><dd>Not provided by this offer</dd></div><div><dt>Drop-off</dt><dd>Not provided by this offer</dd></div><div><dt>Passenger count</dt><dd>Not provided by this offer</dd></div><div><dt>Accessibility requirements</dt><dd>Not provided by this offer</dd></div></dl>
          <p>These details are not included in the offer response. Confirm the journey and any assistance needs with operations before accepting; the app does not infer them.</p>
        </section>
        <div className="driver-action-row"><button type="button" className="button button-primary" aria-describedby={`offer-details-${item.id}`} disabled={response.isPending || responseLock.current || remaining === 0} onClick={() => { if (window.confirm('Accept this ride offer? The pickup, drop-off, passenger count and accessibility requirements are not provided here. Confirm these details with operations before accepting.')) void respondToOffer(item, 'accept'); }}>{response.isPending ? 'Submitting…' : 'Accept offer'}</button><button type="button" className="button button-secondary" disabled={response.isPending || responseLock.current || remaining === 0} onClick={() => { setSelected(item); setReason(''); }}>Reject offer</button><Link className="text-link" to={`/driver/assignments/${item.id}`}>Offer details</Link></div>
      </article>;
    })}</div>}
    {selected && <div className="driver-dialog-backdrop" role="presentation"><section className="driver-dialog" role="dialog" aria-modal="true" aria-labelledby="reject-offer-title"><h2 id="reject-offer-title">Reject this offer?</h2><p>Provide a short reason for operations. This response cannot be undone from the driver portal.</p><label htmlFor="rejection-reason">Reason</label><textarea id="rejection-reason" required maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /><div className="driver-action-row"><button className="button button-secondary" type="button" disabled={response.isPending} onClick={() => setSelected(null)}>Keep offer</button><button className="button button-primary" type="button" disabled={response.isPending || responseLock.current || !reason.trim()} onClick={() => void respondToOffer(selected, 'reject', reason.trim())}>{response.isPending ? 'Submitting…' : 'Confirm rejection'}</button></div></section></div>}
  </main>;
}

export function DriverAssignmentsPage() {
  const assignments = useDriverAssignments();
  const vehicles = useDriverVehicles();
  if (assignments.isLoading || vehicles.isLoading) return <main className="section-wrap driver-portal"><Loading label="Assignments" /></main>;
  if (assignments.isError || vehicles.isError) return <main className="section-wrap driver-portal"><QueryError error={assignments.error ?? vehicles.error} retry={() => { void assignments.refetch(); void vehicles.refetch(); }} /></main>;
  const assignmentData = assignments.data ?? [];
  const vehicleData = vehicles.data ?? [];
  return <main className="section-wrap driver-portal driver-workspace"><header className="driver-page-heading"><p className="eyebrow">DRIVER PORTAL / ASSIGNMENTS</p><h1>My assignments</h1><p>Accepted rides scheduled for now or later.</p></header>
    {assignmentData.length ? <div className="driver-cards">{assignmentData.map((item) => <AssignmentCard key={item.id} item={item} vehicles={vehicleData} />)}</div> : <section className="driver-panel driver-empty"><h2>No upcoming assignments</h2><p>Accepted assignments will appear here. Completed and rejected history is not currently exposed by the driver assignment API.</p><Link to="/driver/offers" className="button button-primary">Check offers</Link></section>}
  </main>;
}

export function DriverAssignmentDetailsPage() {
  const { assignmentId = '' } = useParams();
  const offers = useDriverOffers();
  const assignments = useDriverAssignments();
  const vehicles = useDriverVehicles();
  const assignment = useMemo(() => [...(offers.data ?? []), ...(assignments.data ?? [])].find((item) => item.id === assignmentId || item.booking_id === assignmentId || item.ride_occurrence_id === assignmentId), [offers.data, assignments.data, assignmentId]);
  if (offers.isLoading || assignments.isLoading || vehicles.isLoading) return <main className="section-wrap driver-portal"><Loading label="Assignment details" /></main>;
  if (offers.isError || assignments.isError || vehicles.isError) return <main className="section-wrap driver-portal"><QueryError error={offers.error ?? assignments.error ?? vehicles.error} retry={() => { void offers.refetch(); void assignments.refetch(); void vehicles.refetch(); }} /></main>;
  return <main className="section-wrap driver-portal driver-workspace"><Link to="/driver/assignments" className="text-link">← Back to assignments</Link><header className="driver-page-heading"><p className="eyebrow">DRIVER PORTAL / ASSIGNMENT</p><h1>Assignment details</h1></header>
    {!assignment ? <section className="driver-panel" role="status"><h2>Assignment details unavailable</h2><p>This assignment is not in the active offers or upcoming assignments returned for your account. The current API does not provide historical detail lookup.</p></section> : <article className="driver-panel driver-detail-panel"><p className="card-kicker">{assignment.status.replaceAll('_', ' ')}</p><h2>Assignment {assignment.id.slice(0, 8)}</h2><dl className="driver-card-facts"><div><dt>Ride reference</dt><dd><AssignmentReference item={assignment} /></dd></div><div><dt>Scheduled start</dt><dd><time dateTime={assignment.starts_at}>{new Date(assignment.starts_at).toLocaleString()}</time></dd></div><div><dt>Scheduled end</dt><dd><time dateTime={assignment.ends_at}>{new Date(assignment.ends_at).toLocaleString()}</time></dd></div><div><dt>Vehicle</dt><dd><VehicleLabel vehicleId={assignment.vehicle_id} vehicles={vehicles.data ?? []} /></dd></div><div><dt>Offer expires</dt><dd>{assignment.offer_expires_at ? new Date(assignment.offer_expires_at).toLocaleString() : 'Not applicable'}</dd></div><div><dt>Response</dt><dd>{assignment.responded_at ? new Date(assignment.responded_at).toLocaleString() : 'No response recorded'}</dd></div>{assignment.rejection_reason && <div><dt>Rejection reason</dt><dd>{assignment.rejection_reason}</dd></div>}</dl>
      <aside className="driver-assistance-note"><strong>Passenger journey and assistance information</strong><p>Pickup/drop-off, passenger count and accessibility requirements are not exposed in this driver assignment API. Contact operations for required assistance details. No trip start/completion controls are available in the current backend.</p></aside>
    </article>}
  </main>;
}

