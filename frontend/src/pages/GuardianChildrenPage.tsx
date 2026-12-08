import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import type { Booking, BookingWrite } from '../features/bookings/types';

type Child = {
  relationship_id: string;
  permission_level: string;
  child_user_id: string;
  child_name: string;
  interface_mode: 'standard' | 'senior' | 'child';
};

function localDateTimeMin() {
  const date = new Date(Date.now() + 5 * 60_000);
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

export function GuardianChildrenPage() {
  const { apiRequest, user } = useAuth();
  const [children, setChildren] = useState<Child[]>([]);
  const [bookings, setBookings] = useState<Record<string, Booking[]>>({});
  const [bookingChild, setBookingChild] = useState('');
  const [savingChild, setSavingChild] = useState('');
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    void apiRequest<Child[]>('users/me/caregiver-children')
      .then(async (items) => {
        if (!active) return;
        setChildren(items);
        const manageable = items.filter((item) =>
          ['manage_bookings', 'full'].includes(item.permission_level),
        );
        const entries = await Promise.all(manageable.map(async (item) => [
          item.child_user_id,
          await apiRequest<Booking[]>(`guardian/child-profiles/${item.child_user_id}/bookings`),
        ] as const));
        if (active) setBookings(Object.fromEntries(entries));
      })
      .catch((cause) => {
        if (active) setError(cause instanceof Error ? cause.message : 'Linked children could not be loaded.');
      });
    return () => { active = false; };
  }, [apiRequest]);

  async function createChildBooking(event: FormEvent<HTMLFormElement>, child: Child) {
    event.preventDefault();
    const formElement = event.currentTarget;
    setError('');
    setSuccess('');
    setSavingChild(child.child_user_id);
    const form = new FormData(event.currentTarget);
    const pickupLat = Number(form.get('pickup_latitude'));
    const pickupLon = Number(form.get('pickup_longitude'));
    const dropoffLat = Number(form.get('dropoff_latitude'));
    const dropoffLon = Number(form.get('dropoff_longitude'));
    const localDeparture = String(form.get('scheduled_at') || '');
    const scheduledAt = new Date(localDeparture);
    if (!localDeparture || scheduledAt.getTime() < Date.now() + 5 * 60_000) {
      setError('Choose a pickup time at least five minutes from now.');
      setSavingChild('');
      return;
    }
    const payload: BookingWrite = {
      pickup_label: String(form.get('pickup_label') || '').trim(),
      pickup: { latitude: pickupLat, longitude: pickupLon },
      dropoff_label: String(form.get('dropoff_label') || '').trim(),
      dropoff: { latitude: dropoffLat, longitude: dropoffLon },
      scheduled_at: scheduledAt.toISOString(),
      passenger_count: Number(form.get('passenger_count')),
      accessibility_requirements: [],
      special_assistance_instructions: String(form.get('assistance_instructions') || '').trim() || null,
      notes: null,
    };
    try {
      const booking = await apiRequest<Booking>(
        `guardian/child-profiles/${child.child_user_id}/bookings`,
        { method: 'POST', body: JSON.stringify(payload) },
      );
      const updated = await apiRequest<Booking[]>(
        `guardian/child-profiles/${child.child_user_id}/bookings`,
      );
      setBookings((current) => ({ ...current, [child.child_user_id]: updated }));
      setSuccess(`Ride ${booking.id.slice(0, 8).toUpperCase()} was created for ${child.child_name} by ${user?.full_name ?? 'their guardian'}.`);
      setBookingChild('');
      formElement.reset();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The child ride could not be created.');
    } finally {
      setSavingChild('');
    }
  }

  return (
    <main className="section-wrap phase13-page">
      <header className="phase13-heading">
        <p className="eyebrow">GUARDIAN CARE</p>
        <h1>Your linked children</h1>
        <p>Manage journeys and accessibility only for children with an active caregiver relationship.</p>
      </header>
      {error && <p className="form-error" role="alert">{error}</p>}
      {success && <p className="phase13-success" role="status">{success}</p>}
      {children.length ? (
        <div className="phase13-list">
          {children.map((child) => (
            <article key={child.relationship_id}>
              <div><strong>{child.child_name}</strong><span className="phase13-status">{child.interface_mode} mode</span></div>
              <p>Permission: {child.permission_level.replaceAll('_', ' ')}</p>
              {['manage_bookings', 'full'].includes(child.permission_level) ? <>
                <h2>Journeys</h2>
                {bookings[child.child_user_id]?.length ? (
                  <ul className="driver-list">
                    {bookings[child.child_user_id].map((booking) => (
                      <li key={booking.id}>
                        <strong>{new Date(booking.scheduled_at).toLocaleString()}</strong>
                        <span>{booking.status}</span>
                        <p>{booking.pickup_label} to {booking.dropoff_label}</p>
                        {booking.created_by_user_id && <small>Created by guardian</small>}
                      </li>
                    ))}
                  </ul>
                ) : <p className="phase13-muted">No journeys have been created.</p>}
                {bookingChild === child.child_user_id ? (
                  <form className="phase13-panel" onSubmit={(event) => void createChildBooking(event, child)}>
                    <h3>Book a ride for {child.child_name}</h3>
                    <label className="phase13-field">Pickup location<input name="pickup_label" required maxLength={240} /></label>
                    <div className="driver-form-grid">
                      <label className="phase13-field">Pickup latitude<input name="pickup_latitude" type="number" min="-90" max="90" step="any" required /></label>
                      <label className="phase13-field">Pickup longitude<input name="pickup_longitude" type="number" min="-180" max="180" step="any" required /></label>
                    </div>
                    <label className="phase13-field">Drop-off location<input name="dropoff_label" required maxLength={240} /></label>
                    <div className="driver-form-grid">
                      <label className="phase13-field">Drop-off latitude<input name="dropoff_latitude" type="number" min="-90" max="90" step="any" required /></label>
                      <label className="phase13-field">Drop-off longitude<input name="dropoff_longitude" type="number" min="-180" max="180" step="any" required /></label>
                    </div>
                    <div className="driver-form-grid">
                      <label className="phase13-field">Pickup time<input name="scheduled_at" type="datetime-local" min={localDateTimeMin()} required /></label>
                      <label className="phase13-field">Passengers<select name="passenger_count" defaultValue="1">{Array.from({ length: 12 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}</select></label>
                    </div>
                    <label className="phase13-field">Practical assistance notes<textarea name="assistance_instructions" maxLength={1000} /></label>
                    <div className="phase13-actions">
                      <button className="button button-primary" type="submit" disabled={savingChild === child.child_user_id}>{savingChild === child.child_user_id ? 'Creating ride…' : 'Create child ride'}</button>
                      <button className="button button-secondary" type="button" onClick={() => setBookingChild('')}>Cancel</button>
                    </div>
                  </form>
                ) : <button className="button button-primary" type="button" onClick={() => setBookingChild(child.child_user_id)}>Book a ride for {child.child_name}</button>}
              </> : <p className="phase13-muted">Booking access is not included in this caregiver relationship.</p>}
              {['manage_profile', 'full'].includes(child.permission_level) && <Link className="button button-secondary" to={`/guardian/children/${child.child_user_id}/accessibility`}>Manage accessibility for {child.child_name}</Link>}
            </article>
          ))}
        </div>
      ) : <section className="phase13-panel"><h2>No linked children</h2><p className="phase13-muted">An approved caregiver relationship is required before guardian-managed booking is available.</p></section>}
    </main>
  );
}
