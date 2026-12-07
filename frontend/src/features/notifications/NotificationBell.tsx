import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { useMarkNotificationRead, useNotifications, useUnreadCount } from './api';

export function relatedPath(type: string | null, id: string | null): string | null {
  if (!type || !id) return null;
  if (type === 'driver_assignment') return `/driver/assignments/${encodeURIComponent(id)}`;
  if (type === 'admin_assignment') return '/admin/assignments';
  if (type === 'booking') return `/journeys/${encodeURIComponent(id)}`;
  if (type === 'recurring_booking') return `/journeys/recurring/${encodeURIComponent(id)}`;
  if (type === 'assignment') return `/passenger/assignments/booking/${encodeURIComponent(id)}`;
  if (type === 'ride_occurrence') return `/passenger/assignments/occurrence/${encodeURIComponent(id)}`;
  if (type === 'subscription') return '/passenger/subscriptions/manage';
  return null;
}

export function NotificationBell() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const count = useUnreadCount(Boolean(user));
  const list = useNotifications(false, open);
  const markRead = useMarkNotificationRead();
  if (!user) return null;
  return <div className="notification-bell-wrap" onKeyDown={(event) => { if (event.key === 'Escape') setOpen(false); }}>
    <button className="notification-bell" type="button" aria-label={`Notifications${count.data?.unread_count ? `, ${count.data.unread_count} unread` : ''}`} aria-expanded={open} aria-controls="notification-popover" onClick={() => setOpen((value) => !value)}>
      <svg aria-hidden="true" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" strokeLinecap="round" strokeLinejoin="round" /></svg>{Boolean(count.data?.unread_count) && <span className="notification-count">{count.data!.unread_count > 99 ? '99+' : count.data!.unread_count}</span>}
    </button>
    {open && <section className="notification-popover" id="notification-popover" aria-label="Recent notifications">
      <header><strong>Notifications</strong><Link to="/notifications" onClick={() => setOpen(false)}>View all</Link></header>
      {list.isLoading ? <p role="status">Loading notifications…</p> : list.isError ? <p role="alert">Notifications could not be loaded.</p> : list.data?.items.length ? list.data.items.slice(0, 5).map((item) => {
        const target = relatedPath(item.related_entity_type, item.related_entity_id);
        return <article className={item.read_at ? 'notification-entry' : 'notification-entry unread'} key={item.id}>
          <div><strong>{item.title}</strong><p>{item.message}</p><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></div>
          <div className="notification-entry-actions">{!item.read_at && <button type="button" disabled={markRead.isPending} onClick={() => markRead.mutate(item.id)}>Mark read</button>}{target && <Link to={target} onClick={() => setOpen(false)}>Open</Link>}</div>
        </article>;
      }) : <p className="notification-empty">You’re all caught up.</p>}
      <Link className="notification-settings-link" to="/notifications/preferences" onClick={() => setOpen(false)}>Notification preferences</Link>
    </section>}
  </div>;
}
