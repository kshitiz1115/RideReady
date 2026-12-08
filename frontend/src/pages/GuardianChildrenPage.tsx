import { useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext';

type Child = {
  relationship_id: string;
  permission_level: string;
  child_user_id: string;
  child_name: string;
  interface_mode: 'standard' | 'senior' | 'child';
};

type Booking = {
  id: string;
  status: string;
  scheduled_at: string;
  pickup_label: string;
  dropoff_label: string;
};

export function GuardianChildrenPage() {
  const { apiRequest } = useAuth();
  const [children, setChildren] = useState<Child[]>([]);
  const [bookings, setBookings] = useState<Record<string, Booking[]>>({});
  const [error, setError] = useState('');

  useEffect(() => {
    void apiRequest<Child[]>('users/me/caregiver-children')
      .then(async (items) => {
        setChildren(items);
        const entries = await Promise.all(items.map(async (item) => [
          item.child_user_id,
          await apiRequest<Booking[]>(`guardian/child-profiles/${item.child_user_id}/bookings`),
        ] as const));
        setBookings(Object.fromEntries(entries));
      })
      .catch((cause) => setError(cause instanceof Error ? cause.message : 'Linked children could not be loaded.'));
  }, [apiRequest]);

  return (
    <main className="section-wrap phase13-page">
      <header className="phase13-heading">
        <p className="eyebrow">GUARDIAN CARE</p>
        <h1>Your linked children</h1>
        <p>Manage journeys and accessibility only for children with an active caregiver relationship.</p>
      </header>
      {error && <p className="form-error" role="alert">{error}</p>}
      {children.length ? (
        <div className="phase13-list">
          {children.map((child) => (
            <article key={child.relationship_id}>
              <div><strong>{child.child_name}</strong><span className="phase13-status">{child.interface_mode} mode</span></div>
              <p>Permission: {child.permission_level.replaceAll('_', ' ')}</p>
              <h2>Journeys</h2>
              {bookings[child.child_user_id]?.length ? (
                <ul className="driver-list">
                  {bookings[child.child_user_id].slice(0, 5).map((booking) => (
                    <li key={booking.id}>
                      <strong>{new Date(booking.scheduled_at).toLocaleString()}</strong>
                      <span>{booking.status}</span>
                      <p>{booking.pickup_label} to {booking.dropoff_label}</p>
                    </li>
                  ))}
                </ul>
              ) : <p className="phase13-muted">No journeys have been created.</p>}
            </article>
          ))}
        </div>
      ) : <section className="phase13-panel"><h2>No linked children</h2><p className="phase13-muted">An approved caregiver relationship is required before guardian-managed booking is available.</p></section>}
    </main>
  );
}
