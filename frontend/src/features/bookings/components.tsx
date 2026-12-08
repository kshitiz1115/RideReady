import { Link } from 'react-router-dom';
import type { ReactNode } from 'react';
import { ApiRequestError } from '../../lib/api';
import type { Booking, RecurringBooking } from './types';

export function errorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) {
    if (error.statusCode === 401) return 'Your session expired. Sign in again to continue.';
    if (error.statusCode === 403) return 'Your account does not have permission to do that.';
    if (error.statusCode === 422) return error.message || 'Please review the information and try again.';
    if (error.statusCode && error.statusCode >= 500) return 'The service is temporarily unavailable. Please try again shortly.';
    return error.message;
  }
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.';
}

export function LoadingState({ label = 'Loading your journeys' }: { label?: string }) {
  return <div className="booking-skeleton" role="status" aria-label={label}><span /><span /><span /></div>;
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  return <div className="booking-alert" role="alert"><p>{errorMessage(error)}</p>{retry && <button className="button button-secondary" onClick={retry}>Try again</button>}</div>;
}

export function EmptyState({ title, detail, action }: { title: string; detail: string; action?: ReactNode }) {
  return <div className="booking-empty"><span aria-hidden="true">↗</span><h3>{title}</h3><p>{detail}</p>{action}</div>;
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`booking-status status-${status.replaceAll('_', '-')}`}>{status.replaceAll('_', ' ')}</span>;
}

export function BookingCard({ booking, tracking }: { booking: Booking; tracking?: ReactNode }) {
  return <article className="journey-card">
    <div className="journey-card-top"><div><p className="card-kicker">BOOKING · {booking.id.slice(0, 8).toUpperCase()}</p><h3>{booking.pickup_label} <span aria-hidden="true">→</span> {booking.dropoff_label}</h3></div><StatusBadge status={booking.status} /></div>
    <div className="journey-card-facts"><span>{formatDateTime(booking.scheduled_at)}</span><span>{booking.passenger_count} passenger{booking.passenger_count === 1 ? '' : 's'}</span></div>
    {booking.accessibility_requirements.length > 0 && <p className="journey-accessibility">Accessibility preferences provided</p>}
    {tracking && <div className="journey-tracking">{tracking}</div>}
    <Link className="text-link" to={`/journeys/${booking.id}`}>View booking details <span aria-hidden="true">→</span></Link>
  </article>;
}

export function RecurringCard({ schedule }: { schedule: RecurringBooking }) {
  return <article className="journey-card">
    <div className="journey-card-top"><div><p className="card-kicker">RECURRING · {schedule.id.slice(0, 8).toUpperCase()}</p><h3>{schedule.pickup_label} <span aria-hidden="true">→</span> {schedule.dropoff_label}</h3></div><StatusBadge status={schedule.status} /></div>
    <div className="journey-card-facts"><span>{recurrenceLabel(schedule)}</span><span>{schedule.local_time.slice(0, 5)} · {schedule.timezone_name}</span></div>
    <Link className="text-link" to={`/journeys/recurring/${schedule.id}`}>Manage schedule <span aria-hidden="true">→</span></Link>
  </article>;
}

export function ConfirmDialog({ title, detail, confirmLabel, pending, reason, onReasonChange, onCancel, onConfirm }: {
  title: string; detail: string; confirmLabel: string; pending?: boolean; reason?: string;
  onReasonChange?: (value: string) => void; onCancel: () => void; onConfirm: () => void;
}) {
  return <div className="confirm-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onCancel(); }} onKeyDown={(event) => { if (event.key === 'Escape' && !pending) onCancel(); }}>
    <section className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" aria-describedby="confirm-description">
      <p className="eyebrow">PLEASE CONFIRM</p><h2 id="confirm-title">{title}</h2><p id="confirm-description">{detail}</p>
      {onReasonChange && <label className="booking-field confirm-reason">Reason<textarea autoFocus value={reason ?? ''} onChange={(event) => onReasonChange(event.target.value)} maxLength={500} required rows={3} placeholder="Please provide a brief reason." /></label>}
      <div className="confirm-actions"><button type="button" className="button button-secondary" onClick={onCancel} disabled={pending} autoFocus={!onReasonChange}>Keep this</button><button type="button" className="button button-primary" onClick={onConfirm} disabled={pending || Boolean(onReasonChange && !reason?.trim())}>{pending ? 'Please wait…' : confirmLabel}</button></div>
    </section>
  </div>;
}

export function formatDateTime(value: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
}

export function recurrenceLabel(schedule: RecurringBooking): string {
  if (schedule.frequency === 'weekly' && schedule.weekdays?.length) {
    const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    return `Every ${schedule.interval_count > 1 ? `${schedule.interval_count} weeks · ` : ''}${schedule.weekdays.map((day) => days[day]).join(', ')}`;
  }
  if (schedule.frequency === 'custom') {
    const rule = schedule.custom_rule;
    return `Every ${rule?.interval ?? schedule.interval_count} ${rule?.unit ?? 'interval'}${Number(rule?.interval ?? schedule.interval_count) > 1 ? 's' : ''}`;
  }
  const unit = schedule.frequency === 'daily' ? 'day' : schedule.frequency === 'monthly' ? 'month' : 'week';
  return schedule.interval_count > 1 ? `Every ${schedule.interval_count} ${unit}s` : `Every ${unit}`;
}
