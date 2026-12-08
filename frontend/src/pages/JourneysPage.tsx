import { Link, useSearchParams } from 'react-router-dom';
import type { KeyboardEvent } from 'react';
import { usePassengerAssignments } from '../features/assignments/api';
import { useBookingHistory, useRecurringBookings, useUpcomingBookings } from '../features/bookings/api';
import { BookingCard, EmptyState, ErrorState, LoadingState, RecurringCard } from '../features/bookings/components';

type JourneyTab = 'upcoming' | 'past' | 'recurring';

export function JourneysPage() {
  const [params, setParams] = useSearchParams();
  const requestedTab = params.get('tab');
  const tab: JourneyTab = requestedTab === 'past' || requestedTab === 'recurring' ? requestedTab : 'upcoming';
  const upcoming = useUpcomingBookings();
  const history = useBookingHistory();
  const recurring = useRecurringBookings();
  const assignments = usePassengerAssignments();
  const activeQuery = tab === 'upcoming' ? upcoming : tab === 'past' ? history : recurring;
  const count = tab === 'upcoming' ? upcoming.data?.length : tab === 'past' ? history.data?.length : recurring.data?.length;
  const bookings = tab === 'past' ? history.data : upcoming.data;

  function selectTab(next: JourneyTab) { setParams(next === 'upcoming' ? {} : { tab: next }, { replace: true }); }
  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const tabs: JourneyTab[] = ['upcoming', 'past', 'recurring'];
    const nextIndex = event.key === 'ArrowRight' ? (index + 1) % tabs.length
      : event.key === 'ArrowLeft' ? (index + tabs.length - 1) % tabs.length
        : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
    if (nextIndex < 0) return;
    event.preventDefault();
    selectTab(tabs[nextIndex]);
    document.getElementById(`tab-${tabs[nextIndex]}`)?.focus();
  }

  return <section className="booking-page section-wrap" aria-labelledby="journeys-title">
    <header className="booking-page-heading"><p className="eyebrow"><span className="eyebrow-dot" /> YOUR TRAVEL, TOGETHER</p><h1 id="journeys-title">My journeys</h1><p>View upcoming rides, past requests, and recurring schedules in one place.</p></header>
    <div className="journey-page-actions"><Link className="button button-primary" to="/book">Book a ride <span aria-hidden="true">→</span></Link><Link className="button button-secondary" to="/book/recurring">Set a recurring ride</Link><Link className="text-link" to="/passenger/assignments">Track assignments →</Link></div>
    <div className="journey-tabs" role="tablist" aria-label="Journey categories">
      {([['upcoming', 'Upcoming'], ['past', 'Past & cancelled'], ['recurring', 'Recurring']] as const).map(([value, label], index) => <button key={value} id={`tab-${value}`} role="tab" tabIndex={tab === value ? 0 : -1} aria-selected={tab === value} aria-controls="journey-panel" onKeyDown={(event) => handleTabKeyDown(event, index)} onClick={() => selectTab(value)}>{label}</button>)}
    </div>
    <section id="journey-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="journey-tab-panel">
      {tab !== 'recurring' && assignments.isError && <ErrorState error={assignments.error} retry={() => void assignments.refetch()} />}
      {activeQuery.isLoading ? <LoadingState label={`Loading ${tab} journeys`} /> : activeQuery.isError ? <ErrorState error={activeQuery.error} retry={() => void activeQuery.refetch()} /> : !count ? <EmptyState title={tab === 'upcoming' ? 'No upcoming rides' : tab === 'past' ? 'No past bookings yet' : 'No recurring schedules'} detail={tab === 'upcoming' ? 'Book a one-time ride or create a recurring schedule to get started.' : tab === 'past' ? 'Your completed and cancelled booking history will be saved here.' : 'Set up a repeating journey to make regular trips easier.'} action={tab === 'past' ? undefined : <Link className="text-link" to={tab === 'recurring' ? '/book/recurring' : '/book'}>{tab === 'recurring' ? 'Create a schedule →' : 'Book a ride →'}</Link>} /> : <div className="journey-list">{tab === 'recurring' ? recurring.data?.map((schedule) => <RecurringCard key={schedule.id} schedule={schedule} />) : bookings?.map((booking) => {
        const assignment = assignments.data?.find((item) => item.booking_id === booking.id);
        const currentAssignment = assignment?.current_assignment;
        const status = currentAssignment?.status ?? assignment?.status ?? assignment?.tracking_status;
        const tracking = assignments.isLoading
          ? <p className="journey-tracking-pending" role="status">Checking driver assignment…</p>
          : assignment && status ? <div className="journey-tracking-content">
            <div><p className="card-kicker">DRIVER ASSIGNMENT</p><span className={`booking-status status-${status.replaceAll('_', '-')}`}>{status.replaceAll('_', ' ')}</span></div>
            <p>{assignment.message}</p>
            {currentAssignment?.driver && <p className="journey-tracking-driver">Driver: <strong>{currentAssignment.driver.display_name}</strong></p>}
            <Link className="text-link" to={`/passenger/assignments/booking/${encodeURIComponent(booking.id)}`}>Assignment details and history <span aria-hidden="true">→</span></Link>
          </div> : undefined;
        return <BookingCard key={booking.id} booking={booking} tracking={tracking} />;
      })}</div>}
    </section>
  </section>;
}
