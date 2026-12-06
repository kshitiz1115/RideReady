import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from '../../components/ProtectedRoute';
import { AdminAssignmentHistoryPage, AdminMatchingDetailPage, AdminMatchingPage, PassengerAssignmentDetailsPage, PassengerAssignmentsPage } from './AssignmentPages';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  auth: {
    user: { id: 'p-1', full_name: 'Avery Passenger', roles: ['passenger'] } as { id: string; full_name: string; roles: string[] } | null,
    loading: false,
    hasRole: (...roles: string[]) => roles.some((role) => mocks.auth.user?.roles.includes(role)),
  },
}));
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ ...mocks.auth, apiRequest: mocks.apiRequest }) }));

const bookingId = 'booking-12345678';
const occurrenceId = 'occurrence-12345678';
const assignmentId = 'assignment-12345678';
const detail = {
  id: assignmentId, booking_id: bookingId, ride_occurrence_id: null, status: 'accepted',
  scheduled_at: '2027-01-15T18:00:00Z', ends_at: '2027-01-15T19:00:00Z', timezone_name: 'UTC',
  pickup_label: 'Central Library', pickup: { latitude: 37.7, longitude: -122.4 },
  dropoff_label: 'Community Clinic', dropoff: { latitude: 37.8, longitude: -122.3 }, passenger_count: 2,
  driver: { driver_profile_id: 'driver-1', display_name: 'Jordan Driver', years_experience: 8 },
  vehicle: { vehicle_id: 'vehicle-1', make: 'Access Motors', model: 'CareVan', model_year: 2025, colour: 'Green', registration_number: 'MM-123', registration_region: 'CA', seating_capacity: 5, wheelchair_accessible: true, wheelchair_spaces: 1, capabilities: ['wheelchair_ramp'] },
  offer_expires_at: null, created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-01T10:05:00Z',
  status_history: [{ id: 'event-1', previous_status: null, status: 'offered', created_at: '2026-12-01T10:00:00Z' }, { id: 'event-2', previous_status: 'offered', status: 'accepted', created_at: '2026-12-01T10:05:00Z' }],
};
const passengerSummary = {
  status: 'accepted', scheduled_at: detail.scheduled_at, booking_id: bookingId, ride_occurrence_id: null,
  timezone_name: 'UTC', ride_status: 'confirmed', tracking_status: 'assigned', message: 'A driver has accepted this assignment.',
  current_assignment: detail, history: [detail],
};
const queueItem = {
  target_type: 'occurrence', target_id: occurrenceId, booking_id: null, ride_occurrence_id: occurrenceId,
  ride_status: 'scheduled', scheduled_at: '2027-01-16T10:00:00Z', timezone_name: 'America/Los_Angeles',
  pickup_label: 'North Entrance', dropoff_label: 'Mobility Center', passenger_count: 1,
  assignment_status: null, eligible_candidate_count: 1, matching_outcome: 'eligible_candidates_available',
};
const candidates = [
  { driver_profile_id: 'driver-available', driver_display_name: 'Morgan Driver', vehicle_id: 'vehicle-available', eligible: true, exclusion_reasons: [], distance_meters: 1250, score: 0.91, breakdown: { distance_score: 0.91 } },
  { driver_profile_id: 'driver-excluded', driver_display_name: 'Taylor Driver', vehicle_id: null, eligible: false, exclusion_reasons: ['missing_wheelchair_ramp'], distance_meters: 800, score: null, breakdown: {} },
];
const adminAssignment = {
  id: assignmentId, booking_id: null, ride_occurrence_id: occurrenceId, driver_profile_id: 'driver-available', vehicle_id: 'vehicle-available',
  status: 'accepted', starts_at: detail.scheduled_at, ends_at: detail.ends_at, offer_expires_at: null, responded_at: detail.updated_at,
  rejection_reason: null, cancellation_reason: null, score: 0.9, ranking_breakdown: { distance: 0.9 }, created_by_user_id: 'admin-1', accepted_by_user_id: 'admin-1',
  created_at: detail.created_at, updated_at: detail.updated_at,
  status_history: [{ id: 'admin-event', previous_status: null, status: 'accepted', actor_user_id: 'admin-1', reason: 'Operations decision', created_at: detail.created_at }],
};

function renderApp(path: string, element: ReactNode, roles?: string[]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    {roles ? <Route element={<ProtectedRoute roles={roles as ('passenger' | 'admin')[]} />}>
      <Route path="/passenger/assignments" element={element} /><Route path="/passenger/assignments/:targetType/:targetId" element={element} />
      <Route path="/admin/matching" element={element} /><Route path="/admin/matching/:targetType/:targetId" element={element} />
      <Route path="/admin/assignments" element={element} />
    </Route> : <Route path="*" element={element} />}
    <Route path="/dashboard" element={<div>Dashboard fallback</div>} /><Route path="/login" element={<div>Login fallback</div>} />
  </Routes></MemoryRouter></QueryClientProvider>);
}
function summary(overrides: Record<string, unknown> = {}) { return { ...passengerSummary, ...overrides }; }
function defaultAdminMock(overrides: Record<string, unknown> = {}) {
  mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path === 'admin/matching-queue?limit=100') return [queueItem];
    if (path === 'admin/assignments') return [];
    if (path === `admin/ride-occurrences/${occurrenceId}/candidate-results`) return candidates;
    if (path === `admin/ride-occurrences/${occurrenceId}/assign` && init?.method === 'POST') return adminAssignment;
    return overrides[path] ?? [];
  });
}

beforeEach(() => { mocks.auth.user = { id: 'p-1', full_name: 'Avery Passenger', roles: ['passenger'] }; vi.stubGlobal('confirm', vi.fn(() => true)); });
afterEach(() => { cleanup(); vi.clearAllMocks(); vi.unstubAllGlobals(); });

describe('passenger assignment tracking', () => {
  it('renders booking references, assigned public driver and vehicle, and a link to details', async () => {
    mocks.apiRequest.mockResolvedValue([passengerSummary]);
    renderApp('/passenger/assignments', <PassengerAssignmentsPage />, ['passenger']);
    expect(await screen.findByRole('heading', { name: `Booking ${bookingId.slice(0, 8)}` })).toBeInTheDocument();
    expect(screen.getByText('Jordan Driver')).toBeInTheDocument();
    expect(screen.getByText(/Access Motors CareVan/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /View assignment information/ })).toHaveAttribute('href', `/passenger/assignments/booking/${bookingId}`);
  });

  it('renders unassigned, no-match, and cancelled states through actual response values', async () => {
    mocks.apiRequest.mockResolvedValue([
      summary({ booking_id: 'booking-pending', current_assignment: null, history: [], tracking_status: 'unassigned', status: null, message: 'No driver has been assigned yet.' }),
      summary({ booking_id: 'booking-no-match', current_assignment: null, history: [], tracking_status: 'no_match', status: null, message: 'No eligible driver is currently available for this ride.' }),
      summary({ booking_id: 'booking-cancelled', tracking_status: 'cancelled', status: 'cancelled', current_assignment: { ...detail, status: 'cancelled', driver: null, vehicle: null } }),
    ]);
    renderApp('/passenger/assignments', <PassengerAssignmentsPage />, ['passenger']);
    expect(await screen.findByText('No driver has been assigned yet.')).toBeInTheDocument();
    expect(screen.getByText('No eligible driver is currently available for this ride.')).toBeInTheDocument();
    expect(screen.getByText('cancelled', { selector: '.assignment-status' })).toBeInTheDocument();
  });

  it('shows passenger-safe details and a status timeline without exposing scores or private contact data', async () => {
    mocks.apiRequest.mockResolvedValue(passengerSummary);
    renderApp(`/passenger/assignments/booking/${bookingId}`, <PassengerAssignmentDetailsPage />, ['passenger']);
    expect(await screen.findByText('Jordan Driver')).toBeInTheDocument();
    expect(screen.getByText('Central Library')).toBeInTheDocument();
    expect(screen.getByText('Assignment updates')).toBeInTheDocument();
    expect(screen.getByText('offered → accepted')).toBeInTheDocument();
    expect(screen.getByText(/does not provide live vehicle location or ETA/i)).toBeInTheDocument();
    expect(screen.queryByText(/score|@|phone/i)).not.toBeInTheDocument();
  });

  it('shows a history-unavailable message and API retry action when loading fails', async () => {
    mocks.apiRequest.mockRejectedValueOnce(new Error('Service unavailable')).mockResolvedValueOnce(summary({ history: [], current_assignment: { ...detail, status_history: [] } }));
    renderApp(`/passenger/assignments/booking/${bookingId}`, <PassengerAssignmentDetailsPage />, ['passenger']);
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('No status history available')).toBeInTheDocument();
  });

  it('protects passenger routes from administrators and other roles', async () => {
    mocks.auth.user = { id: 'admin-1', full_name: 'Operator', roles: ['admin'] };
    renderApp('/passenger/assignments', <PassengerAssignmentsPage />, ['passenger']);
    expect(await screen.findByText('Dashboard fallback')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });
});

describe('admin matching and assignment history', () => {
  beforeEach(() => { mocks.auth.user = { id: 'admin-1', full_name: 'Operator', roles: ['admin'] }; });

  it('renders queue metrics and clearly distinguishes recurring occurrences', async () => {
    defaultAdminMock();
    renderApp('/admin/matching', <AdminMatchingPage />, ['admin']);
    expect(await screen.findByRole('heading', { name: 'Matching overview' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: /Review candidates/ })).toBeInTheDocument();
    expect(screen.getByText(/INDIVIDUAL RECURRING OCCURRENCE/)).toBeInTheDocument();
    expect(screen.getByText('No eligible candidates')).toBeInTheDocument();
    expect(screen.getByText('1', { selector: '.assignment-metrics strong' })).toBeInTheDocument();
  });

  it('renders candidate eligibility and exclusion reasons, validates reason, then manually assigns once', async () => {
    defaultAdminMock();
    renderApp(`/admin/matching/occurrence/${occurrenceId}`, <AdminMatchingDetailPage />, ['admin']);
    expect(await screen.findByRole('option', { name: /Morgan Driver/ })).toBeInTheDocument();
    expect(screen.getByText(/missing wheelchair ramp/i)).toBeInTheDocument();
    const submit = screen.getByRole('button', { name: 'Confirm assignment' });
    expect(submit).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText('Eligible driver and vehicle'), 'driver-available:vehicle-available');
    expect(screen.getByText('Backend distance')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Assignment reason'), 'Accessible vehicle confirmed');
    await userEvent.click(submit);
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`admin/ride-occurrences/${occurrenceId}/assign`, expect.objectContaining({ method: 'POST', body: JSON.stringify({ driver_profile_id: 'driver-available', vehicle_id: 'vehicle-available', reason: 'Accessible vehicle confirmed' }) })));
    expect(await screen.findByText(/Assignment .* confirmed and recorded/i)).toBeInTheDocument();
    expect(mocks.apiRequest.mock.calls.filter(([path]) => path === `admin/ride-occurrences/${occurrenceId}/assign`)).toHaveLength(1);
  });

  it('renders admin assignment events and a legacy no-history explanation', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => path === 'admin/assignments' ? [adminAssignment, { ...adminAssignment, id: 'legacy-assignment', status_history: [] }] : []);
    renderApp('/admin/assignments', <AdminAssignmentHistoryPage />, ['admin']);
    expect(await screen.findByText(/Reason: Operations decision/)).toBeInTheDocument();
    expect(screen.getByText('Actor: admin-1')).toBeInTheDocument();
    expect(screen.getByText(/may predate the history migration/i)).toBeInTheDocument();
  });

  it('allows supported reassignment with reason and protects admin pages from passengers', async () => {
    defaultAdminMock();
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'admin/assignments') return [adminAssignment];
      if (path === `admin/assignments/${assignmentId}/reassign` && init?.method === 'POST') return { ...adminAssignment, status: 'offered' };
      if (path === 'admin/matching-queue?limit=100') return [];
      return [];
    });
    renderApp('/admin/assignments', <AdminAssignmentHistoryPage />, ['admin']);
    await userEvent.click(await screen.findByText('Reassignment options'));
    await userEvent.type(screen.getByLabelText('Replacement driver profile ID'), 'driver-new');
    await userEvent.type(screen.getByLabelText('Replacement vehicle ID'), 'vehicle-new');
    await userEvent.type(screen.getByLabelText('Reassignment reason'), 'Vehicle became unavailable');
    await userEvent.click(screen.getByRole('button', { name: 'Submit reassignment' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`admin/assignments/${assignmentId}/reassign`, expect.objectContaining({ method: 'POST' })));
    cleanup(); vi.clearAllMocks();
    mocks.auth.user = { id: 'passenger', full_name: 'Passenger', roles: ['passenger'] };
    renderApp('/admin/matching', <AdminMatchingPage />, ['admin']);
    expect(await screen.findByText('Dashboard fallback')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });
});
