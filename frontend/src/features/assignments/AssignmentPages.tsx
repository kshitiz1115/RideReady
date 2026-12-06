import { useMemo, useState, type FormEvent } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ApiRequestError } from '../../lib/api';
import {
  useAdminAssignments, useCandidateResults, useManualAssignment, useMatchingQueue,
  usePassengerAssignment, usePassengerAssignments, useReassign,
} from './api';
import type { AdminAssignment, AssignmentStatus, CandidateEvaluation, MatchingQueueItem, PassengerAssignmentDetail, PassengerAssignmentSummary, TargetType } from './types';

function messageFor(error: unknown) {
  if (error instanceof ApiRequestError && error.statusCode === 404) return 'This assignment or ride could not be found for your account.';
  if (error instanceof ApiRequestError && error.statusCode === 403) return 'Your account is not authorized to view this information.';
  if (error instanceof ApiRequestError && error.statusCode === 422) return error.message || 'Review the submitted details and try again.';
  return error instanceof Error ? error.message : 'MobilityMate could not load this information. Please try again.';
}
function ErrorPanel({ error, retry }: { error: unknown; retry: () => void }) {
  return <div className="assignment-error" role="alert"><p>{messageFor(error)}</p><button className="button button-secondary" type="button" onClick={retry}>Try again</button></div>;
}
function LoadingPanel({ label }: { label: string }) { return <p className="assignment-loading" role="status">Loading {label}…</p>; }
function StatusBadge({ status }: { status: string }) {
  return <span className={`assignment-status assignment-status-${status.replaceAll('_', '-')}`}>{status.replaceAll('_', ' ')}</span>;
}
function formatWhen(value: string, zone: string) {
  try { return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short', timeZone: zone }).format(new Date(value)); }
  catch { return new Date(value).toLocaleString(); }
}
function shortId(value: string) { return value.length > 12 ? value.slice(0, 8) : value; }
function targetLink(type: TargetType, id: string) { return `/passenger/assignments/${type}/${encodeURIComponent(id)}`; }
function detailHref(item: PassengerAssignmentSummary) {
  const type: TargetType = item.booking_id ? 'booking' : 'occurrence';
  const id = item.booking_id ?? item.ride_occurrence_id;
  return id ? targetLink(type, id) : '/passenger/assignments';
}
function assignmentTitle(item: PassengerAssignmentSummary) {
  return item.booking_id ? `Booking ${shortId(item.booking_id)}` : `Ride occurrence ${shortId(item.ride_occurrence_id ?? '')}`;
}
function filterStatus(item: PassengerAssignmentSummary) {
  if (item.tracking_status === 'cancelled') return 'cancelled';
  if (item.current_assignment?.status === 'completed' || item.history.some((entry) => entry.status === 'completed')) return 'completed';
  if (item.tracking_status === 'assigned') return 'assigned';
  return 'awaiting';
}

function PassengerAssignmentCard({ item }: { item: PassengerAssignmentSummary }) {
  const ride = item.current_assignment;
  const status = ride?.status ?? item.tracking_status;
  return <article className="assignment-card">
    <div className="assignment-card-heading"><div><p className="assignment-kicker">{item.booking_id ? 'ONE-TIME BOOKING' : 'RECURRING RIDE OCCURRENCE'}</p><h2>{assignmentTitle(item)}</h2></div><StatusBadge status={status} /></div>
    <p className="assignment-summary-message">{item.message}</p>
    <dl className="assignment-facts">
      <div><dt>Scheduled pickup</dt><dd><time dateTime={item.scheduled_at}>{formatWhen(item.scheduled_at, item.timezone_name)}</time><small>{item.timezone_name}</small></dd></div>
      {ride && <><div><dt>Pickup</dt><dd>{ride.pickup_label}</dd></div><div><dt>Drop-off</dt><dd>{ride.dropoff_label}</dd></div></>}
      {ride?.driver && <div><dt>Driver</dt><dd>{ride.driver.display_name}</dd></div>}
      {ride?.vehicle && <div><dt>Vehicle</dt><dd>{ride.vehicle.make} {ride.vehicle.model} · {ride.vehicle.registration_number}</dd></div>}
      <div><dt>History</dt><dd>{ride?.status_history.length ?? item.history.reduce((count, entry) => count + entry.status_history.length, 0)} status updates</dd></div>
    </dl>
    <Link className="text-link" to={detailHref(item)}>View assignment information <span aria-hidden="true">→</span></Link>
  </article>;
}

export function PassengerAssignmentsPage() {
  const query = usePassengerAssignments();
  const [params, setParams] = useSearchParams();
  const filter = params.get('status') ?? 'all';
  const items = useMemo(() => (query.data ?? []).filter((item) => filter === 'all' || filterStatus(item) === filter), [query.data, filter]);
  const filters = [['all', 'All'], ['assigned', 'Assigned'], ['awaiting', 'Awaiting assignment'], ['cancelled', 'Cancelled'], ['completed', 'Completed']] as const;
  return <section className="assignment-page section-wrap" aria-labelledby="passenger-assignments-title">
    <header className="assignment-page-heading"><p className="eyebrow">YOUR MOBILITYMATE RIDES</p><h1 id="passenger-assignments-title">Assignment tracking</h1><p>See assignment information and status updates for your bookings and individual recurring ride occurrences.</p></header>
    <div className="assignment-notice">This page shows assignment information and status history. It does not provide live vehicle location or ETA.</div>
    <div className="assignment-tabs" role="tablist" aria-label="Filter assignments">
      {filters.map(([key, label]) => <button key={key} id={`assignment-tab-${key}`} type="button" role="tab" aria-selected={filter === key} onClick={() => setParams(key === 'all' ? {} : { status: key }, { replace: true })}>{label}</button>)}
    </div>
    <section className="assignment-list-panel" role="tabpanel" aria-labelledby={`assignment-tab-${filter}`}>
      {query.isLoading ? <LoadingPanel label="your assignments" /> : query.isError ? <ErrorPanel error={query.error} retry={() => void query.refetch()} /> : items.length === 0 ? <div className="assignment-empty"><span aria-hidden="true">↗</span><h2>{filter === 'all' ? 'No assignment information yet' : `No ${filter} rides`}</h2><p>When you have bookings or generated recurring rides, their assignment status will appear here.</p><Link className="text-link" to="/journeys">Return to my journeys →</Link></div> : <div className="assignment-grid">{items.map((item) => <PassengerAssignmentCard key={item.booking_id ?? item.ride_occurrence_id} item={item} />)}</div>}
    </section>
  </section>;
}

function Coordinates({ label, value }: { label: string; value: { latitude: number; longitude: number } }) {
  return <p className="assignment-coordinate">{label}: {value.latitude.toFixed(5)}, {value.longitude.toFixed(5)}</p>;
}
function PassengerRideDetails({ ride }: { ride: PassengerAssignmentDetail }) {
  return <article className="assignment-card">
    <div className="assignment-card-heading"><div><p className="assignment-kicker">{ride.booking_id ? `BOOKING ${shortId(ride.booking_id)}` : `OCCURRENCE ${shortId(ride.ride_occurrence_id ?? '')}`}</p><h2>Assignment {shortId(ride.id)}</h2></div><StatusBadge status={ride.status} /></div>
    <dl className="assignment-facts">
      <div><dt>Scheduled pickup</dt><dd><time dateTime={ride.scheduled_at}>{formatWhen(ride.scheduled_at, ride.timezone_name)}</time><small>{ride.timezone_name}</small></dd></div>
      <div><dt>Passenger count</dt><dd>{ride.passenger_count}</dd></div>
      <div><dt>Pickup</dt><dd>{ride.pickup_label}<Coordinates label="Coordinates" value={ride.pickup} /></dd></div>
      <div><dt>Drop-off</dt><dd>{ride.dropoff_label}<Coordinates label="Coordinates" value={ride.dropoff} /></dd></div>
      {ride.driver && <div><dt>Driver</dt><dd>{ride.driver.display_name}{ride.driver.years_experience !== null && <small>{ride.driver.years_experience} years driving experience</small>}</dd></div>}
      {ride.vehicle && <div><dt>Vehicle</dt><dd>{ride.vehicle.make} {ride.vehicle.model}{ride.vehicle.model_year ? ` (${ride.vehicle.model_year})` : ''}<small>Registration {ride.vehicle.registration_number} · Capacity {ride.vehicle.seating_capacity}</small><small>{ride.vehicle.wheelchair_accessible ? 'Wheelchair accessible' : 'Standard accessibility configuration'}</small></dd></div>}
      <div><dt>Assignment created</dt><dd><time dateTime={ride.created_at}>{formatWhen(ride.created_at, ride.timezone_name)}</time></dd></div>
    </dl>
  </article>;
}
function PassengerHistory({ history }: { history: PassengerAssignmentDetail[] }) {
  const events = history.flatMap((assignment) => assignment.status_history.map((event) => ({ ...event, assignmentId: assignment.id })))
    .sort((a, b) => a.created_at.localeCompare(b.created_at));
  if (events.length === 0) return <div className="assignment-empty compact"><h2>No status history available</h2><p>No assignment status events have been recorded for this ride.</p></div>;
  return <ol className="assignment-timeline">{events.map((event) => <li key={`${event.assignmentId}-${event.id}`}><span className="timeline-dot" /><div><strong>{event.previous_status ? `${event.previous_status.replaceAll('_', ' ')} → ` : ''}{event.status.replaceAll('_', ' ')}</strong><time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time><small>Assignment {shortId(event.assignmentId)}</small></div></li>)}</ol>;
}
export function PassengerAssignmentDetailsPage() {
  const { targetType, targetId } = useParams();
  const validType: TargetType = targetType === 'occurrence' ? 'occurrence' : 'booking';
  const query = usePassengerAssignment(validType, targetId ?? '');
  return <section className="assignment-page section-wrap" aria-labelledby="passenger-assignment-detail-title">
    <Link className="text-link" to="/passenger/assignments">← All assignment tracking</Link>
    <header className="assignment-page-heading detail-heading"><p className="eyebrow">PASSENGER ASSIGNMENT</p><h1 id="passenger-assignment-detail-title">Ride details</h1></header>
    <div className="assignment-notice">This page shows assignment information and status updates. It does not provide live vehicle location or ETA.</div>
    {query.isLoading ? <LoadingPanel label="assignment details" /> : query.isError ? <ErrorPanel error={query.error} retry={() => void query.refetch()} /> : query.data ? <>
      <div className={`assignment-notice state-${query.data.tracking_status}`} role="status"><strong>{query.data.tracking_status.replaceAll('_', ' ')}</strong><span>{query.data.message}</span></div>
      {(query.data.current_assignment ?? query.data.history.slice(-1)[0]) && <PassengerRideDetails ride={(query.data.current_assignment ?? query.data.history.slice(-1)[0])!} />}
      {query.data.history.some((ride) => ride.status === 'reassignment_required') && <p className="assignment-reassigned-note">This ride has a reassignment in its history. Review the timeline below for prior assignment status.</p>}
      <section className="assignment-card history-card"><p className="assignment-kicker">STATUS HISTORY</p><h2>Assignment updates</h2><PassengerHistory history={query.data.history} /></section>
    </> : <div className="assignment-empty"><h2>Assignment information unavailable</h2><p>No assignment response was returned for this ride.</p></div>}
  </section>;
}

function QueueReference({ item }: { item: MatchingQueueItem }) { return item.target_type === 'booking' ? `Booking ${shortId(item.target_id)}` : `Recurring occurrence ${shortId(item.target_id)}`; }
function QueueCard({ item }: { item: MatchingQueueItem }) {
  return <article className="assignment-card admin-queue-card">
    <div className="assignment-card-heading"><div><p className="assignment-kicker">{item.target_type === 'booking' ? 'ONE-TIME BOOKING' : 'INDIVIDUAL RECURRING OCCURRENCE'}</p><h2>{QueueReference({ item })}</h2></div><StatusBadge status={item.matching_outcome === 'no_eligible_candidates' ? 'no_match' : item.assignment_status ?? 'unassigned'} /></div>
    <dl className="assignment-facts"><div><dt>Scheduled pickup</dt><dd><time dateTime={item.scheduled_at}>{formatWhen(item.scheduled_at, item.timezone_name)}</time><small>{item.timezone_name}</small></dd></div><div><dt>Pickup</dt><dd>{item.pickup_label}</dd></div><div><dt>Drop-off</dt><dd>{item.dropoff_label}</dd></div><div><dt>Passengers</dt><dd>{item.passenger_count}</dd></div><div><dt>Eligible candidates</dt><dd>{item.eligible_candidate_count}</dd></div><div><dt>Ride status</dt><dd>{item.ride_status.replaceAll('_', ' ')}</dd></div></dl>
    <Link className="text-link" to={`/admin/matching/${item.target_type}/${encodeURIComponent(item.target_id)}`}>Review candidates <span aria-hidden="true">→</span></Link>
  </article>;
}
export function AdminMatchingPage() {
  const queue = useMatchingQueue();
  const assignments = useAdminAssignments();
  const history = assignments.data ?? [];
  const noMatch = queue.data?.filter((item) => item.matching_outcome === 'no_eligible_candidates').length ?? 0;
  const assigned = history.filter((item) => item.status === 'accepted').length;
  return <section className="assignment-page section-wrap" aria-labelledby="admin-matching-title">
    <header className="assignment-page-heading"><p className="eyebrow">OPERATIONS CONSOLE</p><h1 id="admin-matching-title">Matching overview</h1><p>Review unassigned bookings and generated recurring ride occurrences. Candidate availability is checked by the backend at the time of review and assignment.</p></header>
    {queue.isError && <ErrorPanel error={queue.error} retry={() => void queue.refetch()} />}
    {assignments.isError && <ErrorPanel error={assignments.error} retry={() => void assignments.refetch()} />}
    {queue.isLoading || assignments.isLoading ? <LoadingPanel label="matching overview" /> : <>
      <div className="assignment-metrics" aria-label="Matching summary"><article><span>Unassigned rides</span><strong>{queue.data?.length ?? 0}</strong></article><article><span>No eligible candidates</span><strong>{noMatch}</strong></article><article><span>Accepted assignments</span><strong>{assigned}</strong></article><article><span>Recorded assignments</span><strong>{history.length}</strong></article></div>
      <div className="assignment-section-heading"><div><p className="assignment-kicker">MATCHING QUEUE</p><h2>Rides awaiting assignment</h2></div><Link className="text-link" to="/admin/assignments">Assignment history →</Link></div>
      {!queue.data?.length ? <div className="assignment-empty"><h2>Queue is clear</h2><p>The matching queue currently contains no eligible future unassigned bookings or occurrences.</p></div> : <div className="assignment-grid">{queue.data.map((item) => <QueueCard key={`${item.target_type}-${item.target_id}`} item={item} />)}</div>}
      <section className="assignment-card recent-activity"><div className="assignment-section-heading"><div><p className="assignment-kicker">RECENT ACTIVITY</p><h2>Latest assignments</h2></div><Link className="text-link" to="/admin/assignments">View all history →</Link></div>{!history.length ? <p>No assignment activity is available yet.</p> : history.slice(0, 5).map((item) => <div className="activity-row" key={item.id}><span>{item.booking_id ? `Booking ${shortId(item.booking_id)}` : `Occurrence ${shortId(item.ride_occurrence_id ?? '')}`}</span><StatusBadge status={item.status} /><time dateTime={item.updated_at}>{new Date(item.updated_at).toLocaleString()}</time></div>)}</section>
    </>}
  </section>;
}

function ManualAssignmentForm({ target, onAssigned }: { target: MatchingQueueItem; onAssigned: (assignment: AdminAssignment) => void }) {
  const candidates = useCandidateResults(target.target_type, target.target_id);
  const mutation = useManualAssignment(target.target_type, target.target_id);
  const [selected, setSelected] = useState('');
  const [reason, setReason] = useState('');
  const [feedback, setFeedback] = useState('');
  const eligible = (candidates.data ?? []).filter((candidate) => candidate.eligible && candidate.vehicle_id);
  const selectedCandidate = eligible.find((candidate) => `${candidate.driver_profile_id}:${candidate.vehicle_id}` === selected);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFeedback('');
    if (!selectedCandidate?.vehicle_id || reason.trim().length < 3) { setFeedback('Select an eligible driver and vehicle and enter a reason of at least 3 characters.'); return; }
    if (!window.confirm('Confirm this manual assignment? The server will recheck all eligibility and availability rules.')) return;
    try {
      const assignment = await mutation.mutateAsync({ driver_profile_id: selectedCandidate.driver_profile_id, vehicle_id: selectedCandidate.vehicle_id, reason: reason.trim() });
      setFeedback('Assignment confirmed successfully.');
      onAssigned(assignment);
    } catch (error) { setFeedback(messageFor(error)); }
  }
  return <section className="assignment-card"><p className="assignment-kicker">ADMIN ACTION</p><h2>Assign an eligible candidate</h2>
    {candidates.isLoading ? <LoadingPanel label="candidate eligibility" /> : candidates.isError ? <ErrorPanel error={candidates.error} retry={() => void candidates.refetch()} /> : eligible.length === 0 ? <div className="assignment-empty compact"><h3>No eligible candidates</h3><p>Candidate results show no driver/vehicle pair currently eligible for this ride.</p></div> : <form className="assignment-form" onSubmit={(event) => void submit(event)}>
      <label>Eligible driver and vehicle<select value={selected} onChange={(event) => setSelected(event.target.value)} required><option value="">Choose an eligible candidate</option>{eligible.map((candidate) => <option key={`${candidate.driver_profile_id}:${candidate.vehicle_id}`} value={`${candidate.driver_profile_id}:${candidate.vehicle_id}`}>{candidate.driver_display_name} · {shortId(candidate.driver_profile_id)} · vehicle {shortId(candidate.vehicle_id!)}</option>)}</select></label>
      {selectedCandidate && <CandidateFacts candidate={selectedCandidate} />}
      <label>Assignment reason <textarea value={reason} onChange={(event) => setReason(event.target.value)} minLength={3} maxLength={500} required rows={3} aria-describedby="manual-reason-help" /></label><small id="manual-reason-help">Required by the API (3–500 characters).</small>
      {feedback && <p className={mutation.isError ? 'assignment-error-text' : 'assignment-success'} role={mutation.isError ? 'alert' : 'status'}>{feedback}</p>}
      <button className="button button-primary" type="submit" disabled={mutation.isPending || !selectedCandidate || reason.trim().length < 3}>{mutation.isPending ? 'Assigning…' : 'Confirm assignment'}</button>
    </form>}
    {candidates.data && candidates.data.some((candidate) => !candidate.eligible) && <details className="excluded-candidates"><summary>Ineligible candidates ({candidates.data.filter((candidate) => !candidate.eligible).length})</summary><ul>{candidates.data.filter((candidate) => !candidate.eligible).map((candidate) => <li key={candidate.driver_profile_id}><strong>{candidate.driver_display_name}</strong><ul>{candidate.exclusion_reasons.map((reason) => <li key={reason}>{reason.replaceAll('_', ' ')}</li>)}</ul></li>)}</ul></details>}
  </section>;
}
function CandidateFacts({ candidate }: { candidate: CandidateEvaluation }) {
  return <dl className="candidate-facts">{candidate.distance_meters !== null && <div><dt>Backend distance</dt><dd>{Math.round(candidate.distance_meters)} m straight-line</dd></div>}{candidate.score !== null && <div><dt>Backend score</dt><dd>{candidate.score.toFixed(3)}</dd></div>}<div><dt>Eligibility</dt><dd>{candidate.eligible ? 'Eligible at query time' : 'Not eligible'}</dd></div><small>Availability and eligibility are revalidated by the server during assignment.</small></dl>;
}

function ReassignForm({ assignment }: { assignment: AdminAssignment }) {
  const mutation = useReassign();
  const [driverId, setDriverId] = useState('');
  const [vehicleId, setVehicleId] = useState('');
  const [reason, setReason] = useState('');
  const [feedback, setFeedback] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setFeedback('');
    if (!window.confirm('Reassign this ride? The existing assignment will remain in history and the backend will validate the replacement.')) return;
    try { await mutation.mutateAsync({ id: assignment.id, driver_profile_id: driverId.trim(), vehicle_id: vehicleId.trim(), reason: reason.trim() }); setFeedback('Replacement offer created.'); }
    catch (error) { setFeedback(messageFor(error)); }
  }
  return <form className="assignment-form reassignment-form" onSubmit={(event) => void submit(event)}><h3>Reassign accepted ride</h3><p>The backend provides the reassignment command but not a replacement-candidate discovery endpoint. Enter known IDs; eligibility and conflicts are validated server-side.</p><label>Replacement driver profile ID<input value={driverId} onChange={(event) => setDriverId(event.target.value)} required /></label><label>Replacement vehicle ID<input value={vehicleId} onChange={(event) => setVehicleId(event.target.value)} required /></label><label>Reassignment reason<textarea value={reason} onChange={(event) => setReason(event.target.value)} minLength={3} maxLength={500} required rows={3} /></label>{feedback && <p role={mutation.isError ? 'alert' : 'status'}>{feedback}</p>}<button className="button button-secondary" type="submit" disabled={mutation.isPending || reason.trim().length < 3}>{mutation.isPending ? 'Submitting…' : 'Submit reassignment'}</button></form>;
}

function AdminAssignmentPanel({ assignment }: { assignment: AdminAssignment }) {
  return <article className="assignment-card"><div className="assignment-card-heading"><div><p className="assignment-kicker">ASSIGNMENT {shortId(assignment.id)}</p><h2>{assignment.booking_id ? `Booking ${shortId(assignment.booking_id)}` : `Occurrence ${shortId(assignment.ride_occurrence_id ?? '')}`}</h2></div><StatusBadge status={assignment.status} /></div><dl className="assignment-facts"><div><dt>Driver profile</dt><dd>{assignment.driver_profile_id}</dd></div><div><dt>Vehicle</dt><dd>{assignment.vehicle_id}</dd></div><div><dt>Scheduled</dt><dd><time dateTime={assignment.starts_at}>{new Date(assignment.starts_at).toLocaleString()}</time></dd></div><div><dt>Created</dt><dd><time dateTime={assignment.created_at}>{new Date(assignment.created_at).toLocaleString()}</time></dd></div></dl><AssignmentEvents events={assignment.status_history} /><details className="assignment-reassign-details"><summary>Reassignment options</summary>{assignment.status === 'accepted' ? <ReassignForm assignment={assignment} /> : <p>Only an accepted assignment can be reassigned by the backend.</p>}</details></article>;
}
function AssignmentEvents({ events }: { events: AdminAssignment['status_history'] }) {
  if (!events.length) return <p className="assignment-history-unavailable">No status history is available. This assignment may predate the history migration.</p>;
  return <ol className="admin-event-list">{events.map((event) => <li key={event.id}><strong>{event.previous_status ? `${event.previous_status} → ` : ''}{event.status.replaceAll('_', ' ')}</strong><time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time><span>Actor: {event.actor_user_id ?? 'Not recorded'}</span><span>Reason: {event.reason ?? 'Not provided'}</span></li>)}</ol>;
}
export function AdminMatchingDetailPage() {
  const { targetType, targetId } = useParams();
  const validType: TargetType = targetType === 'occurrence' ? 'occurrence' : 'booking';
  const queue = useMatchingQueue();
  const assignments = useAdminAssignments();
  const item = queue.data?.find((entry) => entry.target_type === validType && entry.target_id === targetId);
  const related = (assignments.data ?? []).filter((assignment) => validType === 'booking' ? assignment.booking_id === targetId : assignment.ride_occurrence_id === targetId);
  const [success, setSuccess] = useState<AdminAssignment | null>(null);
  return <section className="assignment-page section-wrap" aria-labelledby="admin-matching-detail-title"><Link className="text-link" to="/admin/matching">← Matching queue</Link><header className="assignment-page-heading detail-heading"><p className="eyebrow">OPERATIONS / CANDIDATE REVIEW</p><h1 id="admin-matching-detail-title">{validType === 'booking' ? 'Booking' : 'Recurring occurrence'} {shortId(targetId ?? '')}</h1><p>Candidate results are generated from current backend eligibility checks. A recurring parent schedule is not assigned; this view concerns one ride occurrence.</p></header>
    {queue.isLoading || assignments.isLoading ? <LoadingPanel label="ride assignment context" /> : queue.isError ? <ErrorPanel error={queue.error} retry={() => void queue.refetch()} /> : !item && !success ? <div className="assignment-empty"><h2>Ride is not in the unassigned queue</h2><p>It may already be assigned, no longer be eligible for matching, or not belong to this queue snapshot.</p>{related.map((assignment) => <AdminAssignmentPanel key={assignment.id} assignment={assignment} />)}</div> : !item && success ? <div className="assignment-empty"><p className="assignment-success" role="status">Assignment {shortId(success.id)} confirmed and recorded.</p><p>The ride has left the unassigned queue.</p><Link className="text-link" to="/admin/assignments">View assignment history →</Link></div> : <>
      <QueueCard item={item!} />{success && <p className="assignment-success" role="status">Assignment {shortId(success.id)} confirmed and recorded.</p>}
      <ManualAssignmentForm target={item!} onAssigned={setSuccess} />
      {related.length > 0 && <section className="assignment-section"><h2>Existing assignment history</h2>{related.map((assignment) => <AdminAssignmentPanel key={assignment.id} assignment={assignment} />)}</section>}
    </>}
  </section>;
}

export function AdminAssignmentHistoryPage() {
  const query = useAdminAssignments();
  const [status, setStatus] = useState('all');
  const rows = (query.data ?? []).filter((assignment) => status === 'all' || assignment.status === status);
  return <section className="assignment-page section-wrap" aria-labelledby="admin-assignment-history-title"><header className="assignment-page-heading"><p className="eyebrow">OPERATIONS CONSOLE</p><h1 id="admin-assignment-history-title">Assignment history</h1><p>Review assignments and lifecycle events recorded by the API. Legacy assignments may not have events before the history migration.</p></header>
    <div className="assignment-filter"><label htmlFor="assignment-status-filter">Filter by current assignment status</label><select id="assignment-status-filter" value={status} onChange={(event) => setStatus(event.target.value)}><option value="all">All statuses</option>{(['offered', 'accepted', 'rejected', 'expired', 'cancelled', 'completed', 'reassignment_required'] satisfies AssignmentStatus[]).map((value) => <option key={value} value={value}>{value.replaceAll('_', ' ')}</option>)}</select></div>
    {query.isLoading ? <LoadingPanel label="assignment history" /> : query.isError ? <ErrorPanel error={query.error} retry={() => void query.refetch()} /> : !rows.length ? <div className="assignment-empty"><h2>No assignment history found</h2><p>There are no assignments matching this filter.</p></div> : <div className="assignment-grid">{rows.map((assignment) => <AdminAssignmentPanel key={assignment.id} assignment={assignment} />)}</div>}
  </section>;
}
