import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { BookingCard, EmptyState, ErrorState, LoadingState, RecurringCard } from '../features/bookings/components';
import { useBookingHistory, useRecurringBookings, useUpcomingBookings } from '../features/bookings/api';

export function DashboardPage() {
  const { user, apiRequest } = useAuth();
  const serverMode = user?.passenger_profile?.interface_mode;
  const [interfaceMode, setInterfaceMode] = useState<'standard' | 'senior' | 'child'>(
    () => serverMode ?? (['standard', 'senior', 'child'].includes(localStorage.getItem('rideready-interface-mode') ?? '')
      ? localStorage.getItem('rideready-interface-mode') as 'standard' | 'senior' | 'child'
      : 'standard')
  );
  const [modeError, setModeError] = useState('');
  const [modeSaving, setModeSaving] = useState(false);
  useEffect(() => {
    document.body.dataset.interfaceMode = interfaceMode;
    localStorage.setItem('rideready-interface-mode', interfaceMode);
  }, [interfaceMode]);
  useEffect(() => {
    if (serverMode) setInterfaceMode(serverMode);
  }, [serverMode]);
  async function changeMode(mode: 'standard' | 'senior' | 'child') {
    setModeError('');
    setModeSaving(true);
    try {
      const saved = await apiRequest<{ interface_mode: 'standard' | 'senior' | 'child' }>('users/me/passenger-profile', {
        method: 'PATCH',
        body: JSON.stringify({ interface_mode: mode }),
      });
      setInterfaceMode(saved.interface_mode);
    } catch (cause) {
      setModeError(cause instanceof Error ? cause.message : 'Interface preference could not be saved.');
    } finally {
      setModeSaving(false);
    }
  }
  const passenger = user?.roles.includes('passenger') ?? false;
  const upcoming = useUpcomingBookings(passenger);
  const history = useBookingHistory(passenger);
  const recurring = useRecurringBookings(passenger);

  if (!passenger) return <section className="dashboard-page section-wrap"><header className="booking-page-heading"><p className="eyebrow">YOUR MOBILITY SPACE</p><h1>Welcome, {user?.full_name.split(' ')[0]}.</h1><p>Your account tools are available from the navigation.</p></header>{user?.roles.includes('driver') && <Link className="button button-primary" to="/driver">Open driver portal</Link>}</section>;

  const upcomingRide = upcoming.data?.[0];
  const recent = (history.data ?? []).slice(0, 2);
  return <section className="dashboard-page section-wrap" aria-labelledby="dashboard-title">
    {interfaceMode === 'child' ? <div className="interface-mode-control" aria-label="Current interface mode">
      <span>Experience</span><button type="button" className="active" aria-pressed="true" disabled>Child</button>
    </div> : <div className="interface-mode-control" aria-label="Choose interface size and complexity">
      <span>Experience</span>
      {(['standard', 'senior', 'child'] as const).map((mode) => (
        <button key={mode} type="button" className={interfaceMode === mode ? 'active' : ''} aria-pressed={interfaceMode === mode} disabled={modeSaving} onClick={() => void changeMode(mode)}>
          {mode === 'standard' ? 'Standard' : mode === 'senior' ? 'Senior' : 'Child'}
        </button>
      ))}
    </div>}
    {modeError && <p className="form-error" role="alert">{modeError}</p>}
    <div className="dashboard-heading"><div><p className="eyebrow"><span className="eyebrow-dot" /> YOUR MOBILITY SPACE</p><h1 id="dashboard-title">Good to have you here, {user?.full_name.split(' ')[0]}.</h1><p>Plan ahead, save a routine, or pick up where you left off.</p></div><div className="date-chip">Your dashboard</div></div>
    {interfaceMode === 'child' ? (
      <div className="passenger-quick-actions"><p className="child-mode-notice" role="status">Booking and account changes require an authorized caregiver. You can view journeys and safety tools.</p><Link className="text-link" to="/journeys">View journeys</Link><Link className="text-link" to="/notifications">Trusted updates</Link></div>
    ) : (
      <div className="passenger-quick-actions"><Link className="button button-primary" to="/book">Book a ride <span aria-hidden="true">→</span></Link>{interfaceMode !== 'senior' && <Link className="button button-secondary" to="/book/recurring">Set a recurring ride</Link>}<Link className="text-link" to="/journeys">View all journeys <span aria-hidden="true">→</span></Link></div>
    )}
    <div className="passenger-dashboard-grid">
      <section className="passenger-dashboard-panel next-ride-panel"><div className="passenger-panel-heading"><div><p className="card-kicker">NEXT UP</p><h2>Your upcoming ride</h2></div><Link to="/journeys">See all</Link></div>
        {upcoming.isLoading ? <LoadingState label="Loading upcoming rides" /> : upcoming.isError ? <ErrorState error={upcoming.error} retry={() => void upcoming.refetch()} /> : upcomingRide ? <BookingCard booking={upcomingRide} /> : <EmptyState title="Nothing on the calendar yet" detail="When you request a ride, you’ll find it here." action={<Link className="text-link" to="/book">Plan a ride →</Link>} />}
      </section>
      <section className="passenger-dashboard-panel"><div className="passenger-panel-heading"><div><p className="card-kicker">REPEAT WITH EASE</p><h2>Recurring schedules</h2></div><Link to="/journeys?tab=recurring">Manage</Link></div>
        {recurring.isLoading ? <LoadingState label="Loading recurring schedules" /> : recurring.isError ? <ErrorState error={recurring.error} retry={() => void recurring.refetch()} /> : recurring.data?.length ? <div className="journey-list">{recurring.data.slice(0, 2).map((schedule) => <RecurringCard key={schedule.id} schedule={schedule} />)}</div> : <EmptyState title="No repeating rides" detail="Create a schedule for a journey you make regularly." action={<Link className="text-link" to="/book/recurring">Create a schedule →</Link>} />}
      </section>
      <section className="passenger-dashboard-panel passenger-history-panel"><div className="passenger-panel-heading"><div><p className="card-kicker">RECENTLY</p><h2>Recent booking history</h2></div><Link to="/journeys?tab=past">View history</Link></div>
        {history.isLoading ? <LoadingState label="Loading booking history" /> : history.isError ? <ErrorState error={history.error} retry={() => void history.refetch()} /> : recent.length ? <div className="journey-list">{recent.map((booking) => <BookingCard key={booking.id} booking={booking} />)}</div> : <EmptyState title="Your journey history starts here" detail="Completed and cancelled ride requests will be kept here for reference." />}
      </section>
    </div>
  </section>;
}
