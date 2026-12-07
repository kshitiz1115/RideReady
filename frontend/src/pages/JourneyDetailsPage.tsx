import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { bookingKeys, useBooking, useBookingAction, useOccurrences, useRecurringBookings } from '../features/bookings/api';
import { ConfirmDialog, EmptyState, ErrorState, formatDateTime, LoadingState, recurrenceLabel, StatusBadge } from '../features/bookings/components';
import type { RecurringBooking, RideOccurrence } from '../features/bookings/types';
import { useQueryClient } from '@tanstack/react-query';
import { usePassengerAssignment } from '../features/assignments/api';
import { PassengerSosPanel } from '../features/emergency/PassengerSosPanel';

interface PendingAction { path: string; title: string; detail: string; label: string; needsReason: boolean }

export function JourneyDetailsPage() {
  const { bookingId = '' } = useParams();
  const booking = useBooking(bookingId);
  const assignment = usePassengerAssignment('booking', bookingId);
  const action = useBookingAction();
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [reason, setReason] = useState('');
  const [actionError, setActionError] = useState('');
  const client = useQueryClient();

  async function confirm() {
    if (!pending) return;
    setActionError('');
    try {
      await action.mutateAsync({ path: pending.path, ...(pending.needsReason ? { reason: reason.trim() } : {}) });
      setPending(null);
      setReason('');
      await client.invalidateQueries({ queryKey: bookingKeys.detail(bookingId) });
    } catch (error) { setActionError(error instanceof Error ? error.message : 'The request could not be completed.'); }
  }

  if (booking.isLoading) return <section className="booking-page section-wrap"><LoadingState label="Loading booking details" /></section>;
  if (booking.isError) return <section className="booking-page section-wrap"><ErrorState error={booking.error} retry={() => void booking.refetch()} /></section>;
  const item = booking.data;
  if (!item) return <section className="booking-page section-wrap"><EmptyState title="Booking not found" detail="This booking may have been removed from your account." action={<Link to="/journeys">Back to journeys</Link>} /></section>;
  const cancellable = ['requested', 'confirmed'].includes(item.status) && new Date(item.scheduled_at).getTime() > Date.now();

  return <section className="booking-page section-wrap" aria-labelledby="booking-detail-title">
    <Link className="text-link" to="/journeys">← Back to my journeys</Link>
    <header className="booking-page-heading detail-heading"><p className="eyebrow">BOOKING · {item.id.slice(0, 8).toUpperCase()}</p><div className="detail-title-row"><h1 id="booking-detail-title">Ride details</h1><StatusBadge status={item.status} /></div><p>Review the journey details and current request status.</p></header>
    {actionError && <div className="booking-alert" role="alert">{actionError}</div>}
    <div className="detail-grid">
      <section className="booking-section detail-card"><p className="card-kicker">YOUR JOURNEY</p><h2>{item.pickup_label} <span aria-hidden="true">→</span> {item.dropoff_label}</h2><dl className="detail-facts"><div><dt>Pickup</dt><dd>{item.pickup_label}<small>{item.pickup.latitude.toFixed(5)}, {item.pickup.longitude.toFixed(5)}</small></dd></div><div><dt>Drop-off</dt><dd>{item.dropoff_label}<small>{item.dropoff.latitude.toFixed(5)}, {item.dropoff.longitude.toFixed(5)}</small></dd></div><div><dt>Scheduled</dt><dd>{formatDateTime(item.scheduled_at)}</dd></div><div><dt>Passengers</dt><dd>{item.passenger_count}</dd></div></dl></section>
      <section className="booking-section detail-card"><p className="card-kicker">ACCESSIBILITY AND NOTES</p><h2>Support for your trip</h2>
        {item.accessibility_requirements.length ? <ul className="detail-tag-list">{item.accessibility_requirements.map((requirement, index) => <li key={`${String(requirement.need ?? 'support')}-${index}`}>{String(requirement.need ?? 'Accessibility support').replaceAll('_', ' ')}{requirement.requires_ramp ? ' · ramp' : ''}{requirement.requires_lift ? ' · lift' : ''}</li>)}</ul> : <p>No accessibility preferences added to this booking.</p>}
        {item.special_assistance_instructions && <p><strong>Assistance:</strong> {item.special_assistance_instructions}</p>}{item.notes && <p><strong>Notes:</strong> {item.notes}</p>}
      </section>
    </div>
    {item.status === 'confirmed' && assignment.data?.current_assignment?.status === 'accepted' && (() => {
      const ride = assignment.data.current_assignment;
      const now = Date.now();
      const active = new Date(ride.scheduled_at).getTime() <= now && new Date(ride.ends_at).getTime() >= now;
      return active ? <PassengerSosPanel bookingId={item.id} /> : null;
    })()}
    {item.cancellation_reason && <div className="booking-alert"><strong>Cancellation reason:</strong> {item.cancellation_reason}</div>}
    {cancellable && <section className="booking-section detail-action-card"><div><h2>Need to change plans?</h2><p>Cancellation eligibility is checked by the service when you submit. Applicable cutoff rules may prevent cancellation.</p></div><button className="button button-secondary" onClick={() => setPending({ path: `bookings/${item.id}/cancel`, title: 'Cancel this ride?', detail: 'This keeps a cancellation record in your history; it does not delete the booking.', label: 'Cancel ride', needsReason: true })}>Cancel booking</button></section>}
    {!cancellable && <p className="booking-field-help">This booking is no longer eligible for passenger cancellation.</p>}
    {pending && <ConfirmDialog title={pending.title} detail={pending.detail} confirmLabel={pending.label} pending={action.isPending} reason={reason} onReasonChange={setReason} onCancel={() => { setPending(null); setReason(''); }} onConfirm={() => void confirm()} />}
  </section>;
}

export function RecurringJourneyDetailsPage() {
  const { recurringId = '' } = useParams();
  const schedules = useRecurringBookings();
  const occurrences = useOccurrences(recurringId);
  const action = useBookingAction();
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [reason, setReason] = useState('');
  const [actionError, setActionError] = useState('');
  const schedule = schedules.data?.find((item) => item.id === recurringId);

  async function confirm() {
    if (!pending) return;
    setActionError('');
    try {
      await action.mutateAsync({ path: pending.path, ...(pending.needsReason ? { reason: reason.trim() } : {}) });
      setPending(null);
      setReason('');
    } catch (error) { setActionError(error instanceof Error ? error.message : 'The request could not be completed.'); }
  }

  if (schedules.isLoading || occurrences.isLoading) return <section className="booking-page section-wrap"><LoadingState label="Loading recurring schedule" /></section>;
  if (schedules.isError) return <section className="booking-page section-wrap"><ErrorState error={schedules.error} retry={() => void schedules.refetch()} /></section>;
  if (!schedule) return <section className="booking-page section-wrap"><EmptyState title="Schedule not found" detail="This recurring ride may no longer be available." action={<Link to="/journeys?tab=recurring">Back to schedules</Link>} /></section>;
  const item: RecurringBooking = schedule;

  return <section className="booking-page section-wrap" aria-labelledby="recurring-detail-title">
    <Link className="text-link" to="/journeys?tab=recurring">← Back to recurring rides</Link>
    <header className="booking-page-heading detail-heading"><p className="eyebrow">RECURRING · {item.id.slice(0, 8).toUpperCase()}</p><div className="detail-title-row"><h1 id="recurring-detail-title">Your repeating ride</h1><StatusBadge status={item.status} /></div><p>{recurrenceLabel(item)} · {item.local_time.slice(0, 5)} · {item.timezone_name}</p></header>
    {actionError && <div className="booking-alert" role="alert">{actionError}</div>}
    <section className="booking-section detail-card"><p className="card-kicker">SCHEDULE DETAILS</p><h2>{item.pickup_label} <span aria-hidden="true">→</span> {item.dropoff_label}</h2><dl className="detail-facts"><div><dt>Starts</dt><dd>{item.starts_on}</dd></div><div><dt>Ends</dt><dd>{item.ends_on || 'No end date'}</dd></div><div><dt>Frequency</dt><dd>{recurrenceLabel(item)}</dd></div><div><dt>Passengers</dt><dd>{item.passenger_count}</dd></div></dl><p className="booking-field-help">Generated ride details inherit the current schedule. A pause prevents future generation; existing rides remain listed.</p>
      <div className="detail-action-buttons">{item.status === 'active' && <button className="button button-secondary" onClick={() => setPending({ path: `recurring-bookings/${item.id}/pause`, title: 'Pause this schedule?', detail: 'Already generated rides remain unchanged. New occurrences stop until you resume.', label: 'Pause schedule', needsReason: false })}>Pause schedule</button>}{item.status === 'paused' && <button className="button button-primary" onClick={() => setPending({ path: `recurring-bookings/${item.id}/resume`, title: 'Resume this schedule?', detail: 'Future ride occurrences will be generated again.', label: 'Resume schedule', needsReason: false })}>Resume schedule</button>}{!['cancelled', 'completed'].includes(item.status) && <button className="button button-secondary" onClick={() => setPending({ path: `recurring-bookings/${item.id}/cancel`, title: 'Cancel this schedule?', detail: 'Future unassigned scheduled occurrences may be cancelled. Existing history is preserved.', label: 'Cancel schedule', needsReason: true })}>Cancel schedule</button>}</div>
    </section>
    <section className="booking-section"><div className="passenger-panel-heading"><div><p className="card-kicker">GENERATED RIDES</p><h2>Occurrences</h2></div></div>
      {occurrences.isError ? <ErrorState error={occurrences.error} retry={() => void occurrences.refetch()} /> : !occurrences.data?.length ? <EmptyState title="No rides generated yet" detail="Scheduled rides appear here as the recurrence service creates occurrences." /> : <div className="journey-list">{occurrences.data.map((occurrence: RideOccurrence) => <article className="journey-card occurrence-card" key={occurrence.id}><div className="journey-card-top"><div><p className="card-kicker">RIDE · {occurrence.id.slice(0, 8).toUpperCase()}</p><h3>{formatDateTime(occurrence.scheduled_at)}</h3></div><StatusBadge status={occurrence.status} /></div>{occurrence.cancellation_reason && <p className="booking-field-help">{occurrence.cancellation_reason}</p>}{occurrence.status === 'scheduled' && <div className="detail-action-buttons"><button className="button button-secondary" onClick={() => setPending({ path: `ride-occurrences/${occurrence.id}/skip`, title: 'Skip this ride?', detail: 'Only this generated ride is cancelled; the recurring schedule continues.', label: 'Skip occurrence', needsReason: true })}>Skip this ride</button><button className="button button-secondary" onClick={() => setPending({ path: `ride-occurrences/${occurrence.id}/cancel`, title: 'Cancel this ride?', detail: 'This cancels only the selected ride occurrence.', label: 'Cancel occurrence', needsReason: true })}>Cancel this ride</button></div>}</article>)}</div>}
    </section>
    {pending && <ConfirmDialog title={pending.title} detail={pending.detail} confirmLabel={pending.label} pending={action.isPending} reason={pending.needsReason ? reason : undefined} onReasonChange={pending.needsReason ? setReason : undefined} onCancel={() => { setPending(null); setReason(''); }} onConfirm={() => void confirm()} />}
  </section>;
}
