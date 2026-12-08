import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { ReactNode } from 'react';
import { ProtectedRoute } from '../../components/ProtectedRoute';
import { DriverAssignmentDetailsPage, DriverAssignmentsPage, DriverDashboardPage, DriverOffersPage } from './DriverPortalPages';
import { DriverEmergencyIncidentsPage } from '../emergency/DriverEmergencyIncidentsPage';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  auth: {
    user: { id: 'driver-user', full_name: 'Sam Driver', roles: ['driver'] } as { id: string; full_name: string; roles: string[] } | null,
    loading: false,
    hasRole: (...roles: string[]) => roles.some((role) => mocks.auth.user?.roles.includes(role)),
  },
}));
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ ...mocks.auth, apiRequest: mocks.apiRequest }) }));

const profile = {
  id: 'profile-1', user_id: 'driver-user', legal_name: 'Sam Driver', verification_status: 'verified', background_status: 'cleared',
  review_feedback: null, is_available: false, unavailable_until: null,
  availability_schedules: [{ id: 'schedule-1', weekday: 0, start_time: '08:00:00', end_time: '17:00:00' }],
};
const vehicle = {
  id: 'vehicle-1', registration_number: 'ABC123', registration_region: 'CA', make: 'Mobility', model: 'Van',
  verification_status: 'verified', wheelchair_accessible: true, capabilities: ['wheelchair_ramp'],
};
const offer = {
  id: 'offer-1', booking_id: 'booking-1', ride_occurrence_id: null, driver_profile_id: 'profile-1', vehicle_id: 'vehicle-1',
  status: 'offered', starts_at: new Date(Date.now() + 86_400_000).toISOString(), ends_at: new Date(Date.now() + 90_000_000).toISOString(), offer_expires_at: new Date(Date.now() + 1_800_000).toISOString(),
  responded_at: null, rejection_reason: null, cancellation_reason: null, score: null, ranking_breakdown: {},
};
const assignment = { ...offer, id: 'assignment-1', status: 'accepted', offer_expires_at: null, responded_at: '2027-01-01T00:00:00Z' };

function renderDriver(element: ReactNode, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}>{element}</MemoryRouter></QueryClientProvider>);
}
function driverRoutes(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route element={<ProtectedRoute roles={['driver']} />}><Route path="/driver/dashboard" element={<DriverDashboardPage />} /><Route path="/driver/offers" element={<DriverOffersPage />} /><Route path="/driver/assignments" element={<DriverAssignmentsPage />} /><Route path="/driver/assignments/:assignmentId" element={<DriverAssignmentDetailsPage />} /><Route path="/driver/emergency-incidents" element={<DriverEmergencyIncidentsPage />} /></Route>
    <Route path="/dashboard" element={<div>Dashboard fallback</div>} /><Route path="/login" element={<div>Login page</div>} />
  </Routes></MemoryRouter></QueryClientProvider>);
}
function mockDriverData(overrides: Record<string, unknown> = {}) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path in overrides) return overrides[path];
    if (path === 'drivers/me') return profile;
    if (path === 'drivers/me/vehicles') return [vehicle];
    if (path === 'drivers/me/assignment-offers') return [];
    if (path === 'drivers/me/assignments') return [];
    return {};
  });
}

beforeEach(() => { mocks.auth.user = { id: 'driver-user', full_name: 'Sam Driver', roles: ['driver'] }; vi.stubGlobal('confirm', vi.fn(() => true)); });
afterEach(() => { cleanup(); vi.clearAllMocks(); vi.unstubAllGlobals(); });

describe('driver portal', () => {
  it('loads dashboard status, vehicle, availability schedule and real empty states', async () => {
    mockDriverData();
    driverRoutes('/driver/dashboard');
    expect(await screen.findByRole('heading', { name: /Good to see you, Sam Driver/i })).toBeInTheDocument();
    expect(screen.getByText('No accepted upcoming assignments. New assignments appear here after you accept an offer.')).toBeInTheDocument();
    expect(screen.getByText('Monday')).toBeInTheDocument();
    expect(screen.getByText('1 registered')).toBeInTheDocument();
  });

  it('shows an accessible loading state while driver dashboard requests are pending', () => {
    mocks.apiRequest.mockImplementation(() => new Promise(() => undefined));
    driverRoutes('/driver/dashboard');
    expect(screen.getByRole('status', { name: 'Driver dashboard' })).toHaveTextContent('Loading driver dashboard');
  });

  it('restricts the portal to driver accounts and sends passengers to dashboard', async () => {
    mocks.auth.user = { id: 'passenger', full_name: 'Passenger', roles: ['passenger'] };
    driverRoutes('/driver/offers');
    expect(await screen.findByText('Dashboard fallback')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });

  it('shows verification restrictions and disables availability until approved', async () => {
    mockDriverData();
    mocks.apiRequest.mockImplementation(async (path: string) => path === 'drivers/me' ? { ...profile, verification_status: 'pending' } : path === 'drivers/me/vehicles' || path === 'drivers/me/assignment-offers' || path === 'drivers/me/assignments' ? [] : {});
    driverRoutes('/driver/dashboard');
    expect(await screen.findByRole('heading', { name: 'Driver features are restricted' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Go available' })).toBeDisabled();
  });

  it('updates availability through the existing driver API', async () => {
    mockDriverData();
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'drivers/me' && init?.method === 'PATCH') return { ...profile, is_available: true };
      if (path === 'drivers/me') return profile;
      if (path === 'drivers/me/vehicles' || path === 'drivers/me/assignment-offers' || path === 'drivers/me/assignments') return [];
      return {};
    });
    driverRoutes('/driver/dashboard');
    await userEvent.click(await screen.findByRole('button', { name: 'Go available' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('drivers/me/availability', expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ is_available: true, unavailable_until: null }) })));
  });

  it('shows active offer and explicitly identifies unavailable passenger details', async () => {
    mockDriverData({ 'drivers/me/assignment-offers': [offer] });
    driverRoutes('/driver/offers');
    expect(await screen.findByRole('heading', { name: /Booking booking-1/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Passenger and journey details' })).toBeInTheDocument();
    expect(screen.getAllByText('Not provided by this offer')).toHaveLength(4);
    expect(screen.getByText(/Confirm the journey and any assistance needs with operations before accepting/i)).toBeInTheDocument();
    expect(screen.getByText(/Scheduled start · your local time/i)).toBeInTheDocument();
    expect(screen.getByText(/Expires in/i)).toBeInTheDocument();
  });

  it('accepts an offer and invalidates offer/assignment data', async () => {
    mockDriverData({ 'drivers/me/assignment-offers': [offer] });
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'drivers/me/assignments/offer-1/accept' && init?.method === 'POST') return assignment;
      if (path === 'drivers/me/vehicles') return [vehicle];
      if (path === 'drivers/me/assignment-offers') return [offer];
      return [];
    });
    driverRoutes('/driver/offers');
    await userEvent.click(await screen.findByRole('button', { name: 'Accept offer' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Offer accepted');
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('accessibility requirements are not provided'));
    expect(mocks.apiRequest).toHaveBeenCalledWith('drivers/me/assignments/offer-1/accept', expect.objectContaining({ method: 'POST' }));
  });

  it('prevents a second offer response while acceptance is pending', async () => {
    mockDriverData({ 'drivers/me/assignment-offers': [offer] });
    let finish!: (value: unknown) => void;
    mocks.apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path === 'drivers/me/assignments/offer-1/accept' && init?.method === 'POST') return new Promise((resolve) => { finish = resolve; });
      if (path === 'drivers/me/vehicles') return Promise.resolve([vehicle]);
      if (path === 'drivers/me/assignment-offers') return Promise.resolve([offer]);
      return Promise.resolve([]);
    });
    const user = userEvent.setup();
    driverRoutes('/driver/offers');
    await user.click(await screen.findByRole('button', { name: 'Accept offer' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Submitting…' })).toBeDisabled());
    const acceptCalls = () => mocks.apiRequest.mock.calls.filter(([path, init]) => path === 'drivers/me/assignments/offer-1/accept' && (init as RequestInit)?.method === 'POST');
    expect(acceptCalls()).toHaveLength(1);
    finish(assignment);
    expect(await screen.findByRole('status')).toHaveTextContent('Offer accepted');
  });

  it('rejects with a reason and prevents duplicate submissions while the request is pending', async () => {
    mockDriverData({ 'drivers/me/assignment-offers': [offer] });
    let finish!: (value: unknown) => void;
    mocks.apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path === 'drivers/me/assignments/offer-1/reject' && init?.method === 'POST') return new Promise((resolve) => { finish = resolve; });
      if (path === 'drivers/me/vehicles') return Promise.resolve([vehicle]);
      if (path === 'drivers/me/assignment-offers') return Promise.resolve([offer]);
      return Promise.resolve([]);
    });
    driverRoutes('/driver/offers');
    await userEvent.click(await screen.findByRole('button', { name: 'Reject offer' }));
    await userEvent.type(screen.getByLabelText(/Reason/), 'Unable to make the schedule');
    await userEvent.click(screen.getByRole('button', { name: 'Confirm rejection' }));
    expect(screen.getAllByRole('button', { name: 'Submitting…' }).every((button) => (button as HTMLButtonElement).disabled)).toBe(true);
    expect(mocks.apiRequest).toHaveBeenCalledWith('drivers/me/assignments/offer-1/reject', expect.objectContaining({ method: 'POST', body: JSON.stringify({ reason: 'Unable to make the schedule' }) }));
    finish({ ...offer, status: 'rejected' });
  });

  it('marks offers that expire while open and disables response actions', async () => {
    mockDriverData({ 'drivers/me/assignment-offers': [{ ...offer, offer_expires_at: '2020-01-01T00:00:00Z' }] });
    driverRoutes('/driver/offers');
    expect(await screen.findByText(/expired while this page was open/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Accept offer' })).not.toBeInTheDocument();
  });

  it('lists assignments and shows real response detail without trip-completion controls', async () => {
    mockDriverData({ 'drivers/me/assignments': [assignment] });
    driverRoutes('/driver/assignments');
    expect(await screen.findByRole('heading', { name: /Booking booking-1/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /complete trip|start trip/i })).not.toBeInTheDocument();
  });

  it('shows the actual assignment detail and warns that journey assistance is absent from the response', async () => {
    mockDriverData({ 'drivers/me/assignments': [assignment] });
    driverRoutes('/driver/assignments/assignment-1');
    expect(await screen.findByRole('heading', { name: /Assignment details/i })).toBeInTheDocument();
    expect(screen.getByText(/Passenger journey and assistance information/i)).toBeInTheDocument();
    expect(screen.getByText(/No trip start\/completion controls are available/i)).toBeInTheDocument();
  });

  it('renders empty offers and propagates API errors', async () => {
    mockDriverData();
    driverRoutes('/driver/offers');
    expect(await screen.findByRole('heading', { name: 'No active offers' })).toBeInTheDocument();
    cleanup(); vi.clearAllMocks();
    mocks.apiRequest.mockRejectedValue(new Error('Service unavailable'));
    renderDriver(<DriverOffersPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
  });

  it('lists only returned ride emergency incidents and acknowledges an active incident', async () => {
    const emergency = { id: 'incident-1', incident_reference: 'SOS-123', status: 'active', incident_type: 'passenger assistance', description: null, ride_type: 'booking', ride_id: 'booking-12345678', driver_profile_id: 'profile-1', latitude: null, longitude: null, occurred_at: new Date().toISOString(), created_at: new Date().toISOString(), updated_at: new Date().toISOString(), status_history: [] };
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'drivers/me/emergency-incidents?limit=30&offset=0') return { items: [emergency], total: 1, limit: 30, offset: 0 };
      if (path === 'drivers/me/emergency-incidents/incident-1/acknowledge' && init?.method === 'POST') return { ...emergency, status: 'acknowledged' };
      return [];
    });
    driverRoutes('/driver/emergency-incidents');
    expect(await screen.findByRole('heading', { name: 'SOS-123' })).toBeInTheDocument();
    expect(screen.getByText('Booking · booking-')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Acknowledge incident' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('drivers/me/emergency-incidents/incident-1/acknowledge', expect.objectContaining({ method: 'POST' })));
  });

  it('shows a clear empty state for driver emergency incidents', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => path === 'drivers/me/emergency-incidents?limit=30&offset=0' ? { items: [], total: 0, limit: 30, offset: 0 } : []);
    driverRoutes('/driver/emergency-incidents');
    expect(await screen.findByRole('heading', { name: 'No ride incidents' })).toBeInTheDocument();
  });
});

