import { Link } from 'react-router-dom';
import { useState } from 'react';
import { useMarkAllNotificationsRead, useMarkNotificationRead, useNotifications, useNotificationPreferences, useUpdateNotificationPreferences } from './api';
import { relatedPath } from './NotificationBell';
import './notifications.css';

export function NotificationCenterPage() {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const query = useNotifications(unreadOnly, true, offset);
  const mark = useMarkNotificationRead();
  const markAll = useMarkAllNotificationsRead();
  return <div className="notification-page">
    <div className="notification-page-heading"><div><p className="eyebrow">YOUR UPDATES</p><h1>Notifications</h1><p>Important updates about your MobilityMate account and journeys.</p><Link to="/notifications/preferences">Notification preferences</Link></div><button className="notification-secondary" type="button" disabled={markAll.isPending || !query.data?.items.some((item) => !item.read_at)} onClick={() => markAll.mutate()}>Mark all as read</button></div>
    <div className="notification-filter" role="group" aria-label="Notification filter"><button type="button" aria-pressed={!unreadOnly} onClick={() => { setUnreadOnly(false); setOffset(0); }}>All updates</button><button type="button" aria-pressed={unreadOnly} onClick={() => { setUnreadOnly(true); setOffset(0); }}>Unread</button></div>
    {query.isLoading ? <p role="status">Loading notifications…</p> : query.isError ? <div className="notification-state" role="alert"><p>We couldn’t load your notifications.</p><button type="button" onClick={() => void query.refetch()}>Try again</button></div> : !query.data?.items.length ? <div className="notification-state"><h2>{unreadOnly ? 'No unread updates' : 'You’re all caught up'}</h2><p>New booking, assignment and billing updates will appear here.</p></div> : <div className="notification-list">{query.data.items.map((item) => {
      const target = relatedPath(item.related_entity_type, item.related_entity_id);
      return <article className={`notification-card${item.read_at ? '' : ' unread'}`} key={item.id}><span className="notification-category">{item.category.replaceAll('_', ' ')}</span><h2>{item.title}</h2><p>{item.message}</p><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time><div className="notification-card-actions">{target && <Link to={target}>View related information</Link>}{!item.read_at && <button className="notification-secondary" type="button" disabled={mark.isPending} onClick={() => mark.mutate(item.id)}>Mark as read</button>}</div></article>;
    })}</div>}
    {!query.isLoading && !query.isError && query.data && query.data.total > query.data.limit && <nav className="notification-pagination" aria-label="Notification pages"><button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - query.data!.limit))}>Previous</button><span>Showing {offset + 1}–{Math.min(offset + query.data.limit, query.data.total)} of {query.data.total}</span><button type="button" disabled={offset + query.data.limit >= query.data.total} onClick={() => setOffset(offset + query.data!.limit)}>Next</button></nav>}
    <p className="notification-note">This centre shows notification status and booking information, not live vehicle location or real-time tracking.</p>
  </div>;
}

const preferenceLabels: Array<[keyof Omit<import('./types').NotificationPreferences, 'updated_at'>, string, string]> = [
  ['in_app_enabled', 'In-app notifications', 'Show routine updates in your MobilityMate notification centre. Safety-critical alerts remain enabled.'],
  ['email_enabled', 'Email delivery preference', 'Requests email delivery where a provider is configured; this setting does not confirm email delivery.'],
  ['booking_updates', 'Booking updates', 'Ride booking and recurring schedule changes.'],
  ['assignment_updates', 'Assignment updates', 'Driver offers and assignment changes.'],
  ['billing_updates', 'Billing updates', 'Subscription, payment and refund updates.'],
  ['reminders', 'Ride reminders', 'Upcoming ride reminders.'],
];

export function NotificationPreferencesPage() {
  const query = useNotificationPreferences();
  const update = useUpdateNotificationPreferences();
  return <div className="notification-page"><div className="notification-page-heading"><div><p className="eyebrow">SETTINGS</p><h1>Notification preferences</h1><p>Choose which optional updates you want to receive.</p></div><Link to="/notifications">Back to notifications</Link></div>
    {query.isLoading ? <p role="status">Loading preferences…</p> : query.isError ? <div className="notification-state" role="alert"><p>Preferences could not be loaded.</p><button type="button" onClick={() => void query.refetch()}>Try again</button></div> : <div className="notification-preferences">{preferenceLabels.map(([key, title, description]) => <label className="notification-preference" key={key}><span><strong>{title}</strong><small>{description}</small></span><input type="checkbox" checked={query.data?.[key] ?? false} disabled={update.isPending} onChange={(event) => update.mutate({ [key]: event.target.checked })} /></label>)}<p className="notification-note">Safety-critical notifications cannot be suppressed by these preferences. Email may be simulated in development; real email requires configured infrastructure.</p>{update.isError && <p role="alert">Your preference update failed. Please try again.</p>}{update.isSuccess && <p role="status">Preference saved.</p>}</div>}
  </div>;
}
