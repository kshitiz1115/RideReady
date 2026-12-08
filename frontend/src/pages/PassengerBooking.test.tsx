import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { ReactNode } from 'react';
import { ProtectedRoute } from '../components/ProtectedRoute';
import { BookingFormPage } from '../features/bookings/BookingFormPage';
import { RecurringBookingPage } from '../features/bookings/RecurringBookingPage';
import { DashboardPage } from './DashboardPage';
import { JourneysPage } from './JourneysPage';
import { JourneyDetailsPage, RecurringJourneyDetailsPage } from './JourneyDetailsPage';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  auth: {
    user: { id: 'user-1', full_name: 'Avery Passenger', roles: ['passenger'] } as {
      id: string;
      full_name: string;
      roles: string[];
      passenger_profile?: { interface_mode: 'standard' | 'senior' | 'child' };
    } | null,
    loading: false,
    hasRole: (...roles: string[]) => roles.some((role) => mocks.auth.user?.roles.includes(role)),
  },
}));
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ ...mocks.auth, apiRequest: mocks.apiRequest }) }));

const booking = {
  id: '12345678-1111-4111-8111-123456789abc', status: 'requested', scheduled_at: '2027-01-15T18:00:00Z',
  pickup_label: 'Home', pickup: { latitude: 37.7, longitude: -122.4 }, dropoff_label: 'Clinic',
  dropoff: { latitude: 37.8, longitude: -122.3 }, passenger_count: 1,
  accessibility_requirements: [], special_assistance_instructions: null, notes: null, cancellation_reason: null,
};
const activeBooking = { ...booking, status: 'confirmed' as const };
const activeAssignment = {
  status: 'accepted', scheduled_at: new Date(Date.now() - 60_000).toISOString(), ends_at: new Date(Date.now() + 3_600_000).toISOString(),
};
const incident = {
  id: 'incident-1', incident_reference: 'SOS-ABC123', status: 'active', incident_type: 'passenger assistance', description: null,
  ride_type: 'booking', ride_id: booking.id, driver_profile_id: 'driver-profile', latitude: null, longitude: null,
  occurred_at: new Date().toISOString(), created_at: new Date().toISOString(), updated_at: new Date().toISOString(), status_history: [],
};
const recurring = {
  id: 'recurring-1234', frequency: 'weekly', interval_count: 1, weekdays: [0, 2], custom_rule: null,
  starts_on: '2027-01-12', ends_on: null, local_time: '09:00:00', timezone_name: 'UTC', status: 'active',
  pickup_label: 'Home', dropoff_label: 'Clinic', passenger_count: 1,
};

function renderPage(element: ReactNode, path = '/') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><MemoryRouter initialEntries={[path]}>{element}</MemoryRouter></QueryClientProvider>);
}

function bookingRoutes(path = '/journeys/12345678-1111-4111-8111-123456789abc') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/journeys/:bookingId" element={<JourneyDetailsPage />} />
    <Route path="/journeys/recurring/:recurringId" element={<RecurringJourneyDetailsPage />} />
    <Route path="*" element={<div>Not found</div>} />
  </Routes></MemoryRouter></QueryClientProvider>);
}

afterEach(() => { cleanup(); vi.clearAllMocks(); localStorage.removeItem('rideready-interface-mode'); });
beforeEach(() => {
  mocks.auth.user = { id: 'user-1', full_name: 'Avery Passenger', roles: ['passenger'], passenger_profile: { interface_mode: 'standard' } };
  mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) =>
    path === 'users/me/passenger-profile' && init?.method === 'PATCH'
      ? { interface_mode: JSON.parse(String(init.body)).interface_mode }
      : []);
});

describe('passenger booking experience', () => {
  it('loads the passenger dashboard from real query responses and shows empty states', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => path === 'bookings/upcoming' || path === 'bookings/history' || path === 'recurring-bookings' ? [] : []);
    renderPage(<DashboardPage />);
    expect(await screen.findByRole('heading', { name: /Good to have you here, Avery/i })).toBeInTheDocument();
    expect(await screen.findByText('Nothing on the calendar yet')).toBeInTheDocument();
    expect(screen.getByText('No repeating rides')).toBeInTheDocument();
  });

  it('uses the server interface preference instead of stale local storage', async () => {
    localStorage.setItem('rideready-interface-mode', 'child');
    mocks.auth.user = {
      id: 'user-1', full_name: 'Avery Passenger', roles: ['passenger'],
      passenger_profile: { interface_mode: 'senior' },
    };
    renderPage(<DashboardPage />);
    expect(await screen.findByRole('button', { name: 'Senior' })).toHaveAttribute('aria-pressed', 'true');
    expect(document.body).toHaveAttribute('data-interface-mode', 'senior');
    expect(screen.getByRole('link', { name: /Book a ride/ })).toBeInTheDocument();
  });

  it('saves a mode change before applying it and reports persistence errors', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'users/me/passenger-profile' && init?.method === 'PATCH') {
        throw new Error('Preference save failed.');
      }
      return [];
    });
    renderPage(<DashboardPage />);
    await userEvent.click(screen.getByRole('button', { name: 'Senior' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Preference save failed.');
    expect(screen.getByRole('button', { name: 'Standard' })).toHaveAttribute('aria-pressed', 'true');
    expect(document.body).toHaveAttribute('data-interface-mode', 'standard');
  });

  it('keeps child mode locked in the interface and hides independent booking actions', async () => {
    mocks.auth.user = {
      id: 'child-user', full_name: 'Sam Passenger', roles: ['passenger'],
      passenger_profile: { interface_mode: 'child' },
    };
    renderPage(<DashboardPage />);
    expect(await screen.findByRole('button', { name: 'Child' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Standard' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Book a ride/ })).not.toBeInTheDocument();
    expect(screen.getByText(/authorized caregiver/i)).toBeInTheDocument();
  });

  it('lists upcoming journey results from the booking API', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === 'bookings/upcoming') return [booking];
      if (path === 'passengers/me/assignments?limit=100') return [{
        status: 'accepted', scheduled_at: booking.scheduled_at, booking_id: booking.id, ride_occurrence_id: null,
        timezone_name: 'UTC', ride_status: 'confirmed', tracking_status: 'assigned', message: 'Your driver has accepted this ride.',
        current_assignment: {
          id: 'assignment-1', booking_id: booking.id, ride_occurrence_id: null, status: 'accepted',
          scheduled_at: booking.scheduled_at, ends_at: '2027-01-15T19:00:00Z', timezone_name: 'UTC',
          pickup_label: booking.pickup_label, pickup: booking.pickup, dropoff_label: booking.dropoff_label, dropoff: booking.dropoff,
          passenger_count: booking.passenger_count, driver: { driver_profile_id: 'driver-1', display_name: 'Alex Driver', years_experience: 5 },
          vehicle: null, offer_expires_at: null, created_at: booking.scheduled_at, updated_at: booking.scheduled_at, status_history: [],
        },
        history: [],
      }];
      return [];
    });
    renderPage(<JourneysPage />, '/journeys');
    expect(await screen.findByRole('heading', { name: /Home.*Clinic/ })).toBeInTheDocument();
    expect(await screen.findByText('Your driver has accepted this ride.')).toBeInTheDocument();
    expect(screen.getByText('Driver:')).toHaveTextContent('Alex Driver');
    expect(screen.getByRole('link', { name: /Assignment details and history/ })).toHaveAttribute('href', `/passenger/assignments/booking/${booking.id}`);
  });

  it('shows a loading state while passenger journey queries are pending', () => {
    mocks.apiRequest.mockImplementation(() => new Promise(() => undefined));
    renderPage(<DashboardPage />);
    expect(screen.getByRole('status', { name: 'Loading upcoming rides' })).toBeInTheDocument();
  });

  it('validates a one-time booking before posting', async () => {
    renderPage(<BookingFormPage />);
    expect(screen.getAllByText(/Copy them from a trusted maps app/i)).toHaveLength(2);
    await userEvent.click(screen.getByRole('button', { name: /request this ride/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Please correct the highlighted fields');
    expect(mocks.apiRequest).not.toHaveBeenCalled();
    expect(screen.getAllByPlaceholderText('37.7749')[0]).toHaveAttribute('aria-describedby', expect.stringContaining('pickup-latitude-error'));
  });

  it('submits a one-time booking and shows the real booking reference', async () => {
    mocks.apiRequest.mockResolvedValue(booking);
    renderPage(<BookingFormPage />);
    const labels = screen.getAllByLabelText('Location name');
    await userEvent.type(labels[0], 'Home');
    await userEvent.type(labels[1], 'Clinic');
    const latitudes = screen.getAllByLabelText('Latitude');
    const longitudes = screen.getAllByLabelText('Longitude');
    fireEvent.change(latitudes[0], { target: { value: '37.7' } });
    fireEvent.change(longitudes[0], { target: { value: '-122.4' } });
    fireEvent.change(latitudes[1], { target: { value: '37.8' } });
    fireEvent.change(longitudes[1], { target: { value: '-122.3' } });
    const future = new Date(Date.now() + 86_400_000);
    future.setMinutes(future.getMinutes() - future.getTimezoneOffset());
    fireEvent.change(screen.getByLabelText('Pickup date and time'), { target: { value: future.toISOString().slice(0, 16) } });
    await userEvent.click(screen.getByRole('button', { name: /request this ride/i }));
    expect(await screen.findByText(/is awaiting confirmation/i)).toBeInTheDocument();
    expect(screen.getByText('#12345678')).toBeInTheDocument();
    expect(mocks.apiRequest).toHaveBeenCalledWith('bookings', expect.objectContaining({ method: 'POST' }));
    expect(screen.getByText(/A driver has not been assigned/)).toBeInTheDocument();
  });

  it('shows useful backend errors when booking creation fails', async () => {
    mocks.apiRequest.mockRejectedValue(new Error('Scheduled time is not available.'));
    renderPage(<BookingFormPage />);
    const labels = screen.getAllByLabelText('Location name');
    await userEvent.type(labels[0], 'Home');
    await userEvent.type(labels[1], 'Clinic');
    const coords = screen.getAllByRole('spinbutton');
    for (let index = 0; index < 4; index += 1) fireEvent.change(coords[index], { target: { value: index % 2 === 0 ? '37.7' : '-122.4' } });
    const future = new Date(Date.now() + 86_400_000);
    future.setMinutes(future.getMinutes() - future.getTimezoneOffset());
    fireEvent.change(screen.getByLabelText('Pickup date and time'), { target: { value: future.toISOString().slice(0, 16) } });
    await userEvent.click(screen.getByRole('button', { name: /request this ride/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Scheduled time is not available.');
  });

  it('validates weekly recurrence and submits supported schedule fields', async () => {
    renderPage(<RecurringBookingPage />);
    const labels = screen.getAllByLabelText('Location name');
    await userEvent.type(labels[0], 'Home');
    await userEvent.type(labels[1], 'Clinic');
    const coords = screen.getAllByRole('spinbutton');
    for (let index = 0; index < 4; index += 1) fireEvent.change(coords[index], { target: { value: index % 2 === 0 ? '37.7' : '-122.4' } });
    await userEvent.click(screen.getByRole('button', { name: /save recurring schedule/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select at least one weekday');
    expect(mocks.apiRequest).not.toHaveBeenCalled();
    await userEvent.click(screen.getByLabelText('Monday'));
    mocks.apiRequest.mockResolvedValue(recurring);
    await userEvent.click(screen.getByRole('button', { name: /save recurring schedule/i }));
    expect(await screen.findByText(/Individual rides will appear as occurrences/)).toBeInTheDocument();
    const request = mocks.apiRequest.mock.calls.find(([path]) => path === 'recurring-bookings');
    if (!request) throw new Error('Recurring schedule request was not sent.');
    const requestOptions = request[1] as RequestInit;
    const payload = JSON.parse(String(requestOptions.body));
    expect(payload.frequency).toBe('weekly');
    expect(payload.weekdays).toContain(0);
  });

  it('loads upcoming journeys and cancels a booking after confirmation', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => path === 'bookings/12345678-1111-4111-8111-123456789abc' ? booking : []);
    bookingRoutes();
    expect(await screen.findByRole('heading', { name: 'Ride details' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /cancel booking/i }));
    const reason = screen.getByLabelText('Reason');
    await userEvent.type(reason, 'Plans changed');
    mocks.apiRequest.mockResolvedValue({ ...booking, status: 'cancelled', cancellation_reason: 'Plans changed' });
    await userEvent.click(screen.getByRole('button', { name: 'Cancel ride' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`bookings/${booking.id}/cancel`, expect.objectContaining({ method: 'POST' })));
  });

  it('shows SOS only for an active accepted ride and activates after confirmation with a retry-stable idempotency key', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === `bookings/${booking.id}`) return activeBooking;
      if (path === `bookings/${booking.id}/assignments`) return { current_assignment: activeAssignment };
      if (path === 'emergency/incidents' && init?.method === 'POST') return incident;
      if (path === 'emergency/incidents/incident-1') return incident;
      return [];
    });
    bookingRoutes();
    expect(await screen.findByRole('heading', { name: 'Ride details' })).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Request emergency assistance' }));
    expect(screen.getByText(/does not contact police, ambulance or emergency services/i)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Optional description'), 'Need help boarding');
    await userEvent.click(screen.getByRole('button', { name: 'Confirm SOS request' }));
    expect(await screen.findByRole('heading', { name: /Incident SOS-ABC123/ })).toBeInTheDocument();
    const post = mocks.apiRequest.mock.calls.find(([path, init]) => path === 'emergency/incidents' && (init as RequestInit)?.method === 'POST');
    expect(post).toBeDefined();
    const options = post?.[1] as RequestInit;
    expect(options.headers).toEqual({ 'Idempotency-Key': expect.any(String) });
    expect(JSON.parse(String(options.body))).toMatchObject({ ride_type: 'booking', ride_id: booking.id, description: 'Need help boarding' });
    expect(screen.getByText(/Status:/i)).toHaveTextContent('active');
  });

  it('does not offer SOS for a booking outside an accepted active ride window', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => path === `bookings/${booking.id}` ? activeBooking : path === `bookings/${booking.id}/assignments` ? { current_assignment: { ...activeAssignment, scheduled_at: new Date(Date.now() - 7_200_000).toISOString(), ends_at: new Date(Date.now() - 3_600_000).toISOString() } } : []);
    bookingRoutes();
    expect(await screen.findByRole('heading', { name: 'Ride details' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Request emergency assistance' })).not.toBeInTheDocument();
  });

  it('keeps the same idempotency key when activation is retried after an API error', async () => {
    let attempt = 0;
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === `bookings/${booking.id}`) return activeBooking;
      if (path === `bookings/${booking.id}/assignments`) return { current_assignment: activeAssignment };
      if (path === 'emergency/incidents' && init?.method === 'POST') {
        attempt += 1;
        if (attempt === 1) throw new Error('Network interrupted');
        return incident;
      }
      if (path === 'emergency/incidents/incident-1') return incident;
      return [];
    });
    bookingRoutes();
    await userEvent.click(await screen.findByRole('button', { name: 'Request emergency assistance' }));
    await userEvent.click(screen.getByRole('button', { name: 'Confirm SOS request' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Network interrupted');
    const retryKey = (mocks.apiRequest.mock.calls.find(([path]) => path === 'emergency/incidents')?.[1] as RequestInit).headers;
    await userEvent.click(screen.getByRole('button', { name: 'Confirm SOS request' }));
    await screen.findByRole('heading', { name: /Incident SOS-ABC123/ });
    const keys = mocks.apiRequest.mock.calls.filter(([path]) => path === 'emergency/incidents').map(([, init]) => (init as RequestInit).headers);
    expect(keys).toHaveLength(2);
    expect(keys[1]).toEqual(retryKey);
  });

  it('pauses/resumes a recurring schedule and can skip one generated occurrence', async () => {
    const occurrence = { id: 'occ-1', scheduled_at: '2027-01-12T09:00:00Z', status: 'scheduled', cancelled_at: null, cancellation_reason: null };
    let paused = false;
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === 'recurring-bookings') return [{ ...recurring, status: paused ? 'paused' : 'active' }];
      if (path.endsWith('/occurrences')) return [occurrence];
      if (path.endsWith('/pause')) { paused = true; return { ...recurring, status: 'paused' }; }
      if (path.endsWith('/resume')) { paused = false; return { ...recurring, status: 'active' }; }
      return recurring;
    });
    bookingRoutes('/journeys/recurring/recurring-1234');
    expect(await screen.findByRole('heading', { name: 'Your repeating ride' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Pause schedule' }));
    const pauseDialog = screen.getByRole('alertdialog');
    await userEvent.click(within(pauseDialog).getByRole('button', { name: 'Pause schedule' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('recurring-bookings/recurring-1234/pause', expect.objectContaining({ method: 'POST' })));
    const resume = await screen.findByRole('button', { name: 'Resume schedule' });
    await userEvent.click(resume);
    const resumeDialog = screen.getByRole('alertdialog');
    await userEvent.click(within(resumeDialog).getByRole('button', { name: 'Resume schedule' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('recurring-bookings/recurring-1234/resume', expect.objectContaining({ method: 'POST' })));
    await userEvent.click(screen.getByRole('button', { name: 'Skip this ride' }));
    await userEvent.type(screen.getByLabelText('Reason'), 'Unavailable');
    await userEvent.click(screen.getByRole('button', { name: 'Skip occurrence' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('ride-occurrences/occ-1/skip', expect.objectContaining({ method: 'POST' })));
  });

  it('cancels a recurring schedule and refreshes its status while preserving occurrence history', async () => {
    let status: string = 'active';
    const occurrence: { id: string; scheduled_at: string; status: string; cancelled_at: string | null; cancellation_reason: string | null } = { id: 'occ-1', scheduled_at: '2027-01-12T09:00:00Z', status: 'scheduled', cancelled_at: null, cancellation_reason: null };
    let occurrences = [occurrence];
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'recurring-bookings') return [{ ...recurring, status }];
      if (path === 'recurring-bookings/recurring-1234/occurrences') return occurrences;
      if (path === 'recurring-bookings/recurring-1234/cancel' && init?.method === 'POST') {
        status = 'cancelled';
        occurrences = [{ ...occurrence, status: 'cancelled', cancellation_reason: 'Plans changed' }];
        return { ...recurring, status };
      }
      return [];
    });
    bookingRoutes('/journeys/recurring/recurring-1234');
    expect(await screen.findByRole('heading', { name: 'Your repeating ride' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Cancel schedule' }));
    const dialog = screen.getByRole('alertdialog');
    await userEvent.type(within(dialog).getByLabelText('Reason'), 'Plans changed');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel schedule' }));

    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(
      'recurring-bookings/recurring-1234/cancel',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ reason: 'Plans changed' }) }),
    ));
    await waitFor(() => expect(screen.getAllByText('cancelled').length).toBeGreaterThanOrEqual(2));
    expect(screen.queryByRole('button', { name: 'Cancel schedule' })).not.toBeInTheDocument();
    expect(screen.getByText('Plans changed')).toBeInTheDocument();
  });

  it('redirects unauthenticated users from passenger booking routes', async () => {
    mocks.auth.user = null;
    renderPage(<Routes><Route path="/login" element={<h1>Sign in</h1>} /><Route element={<ProtectedRoute roles={['passenger']} />}><Route path="/book" element={<BookingFormPage />} /></Route></Routes>, '/book');
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });
});
