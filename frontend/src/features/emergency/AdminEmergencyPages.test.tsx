import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from '../../components/ProtectedRoute';
import { ApiRequestError } from '../../lib/api';
import { AdminEmergencyIncidentDetailsPage, AdminEmergencyIncidentsPage } from './AdminEmergencyPages';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  auth: { user: { id: 'admin-1', full_name: 'Alex Admin', roles: ['admin'] } as { id: string; full_name: string; roles: string[] } | null, loading: false, hasRole: (...roles: string[]) => roles.some((role) => mocks.auth.user?.roles.includes(role)) },
}));
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ ...mocks.auth, apiRequest: mocks.apiRequest }) }));

const incident = {
  id: 'incident-1234', incident_reference: 'SOS-ABC123', status: 'active', incident_type: 'medical assistance', description: 'Passenger requested help',
  ride_type: 'occurrence', ride_id: 'ride-occurrence-123', driver_profile_id: 'driver-profile-123', latitude: 37.7, longitude: -122.4,
  occurred_at: '2026-12-07T10:00:00Z', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z',
  status_history: [{ previous_status: null, status: 'active', actor_user_id: 'user-actor-123', reason: 'SOS activated', created_at: '2026-12-07T10:00:00Z' }],
};

function renderAdmin(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route element={<ProtectedRoute roles={['admin']} />}><Route path="/admin/emergency/incidents" element={<AdminEmergencyIncidentsPage />} /><Route path="/admin/emergency/incidents/:incidentId" element={<AdminEmergencyIncidentDetailsPage />} /></Route>
    <Route path="/dashboard" element={<p>Dashboard fallback</p>} /><Route path="/login" element={<p>Sign in fallback</p>} />
  </Routes></MemoryRouter></QueryClientProvider>);
}

beforeEach(() => { mocks.auth.user = { id: 'admin-1', full_name: 'Alex Admin', roles: ['admin'] }; });
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe('admin emergency response dashboard', () => {
  it('lists backend incidents with status, reference, ride, and available description', async () => {
    mocks.apiRequest.mockResolvedValue({ items: [incident], total: 1, limit: 30, offset: 0 });
    renderAdmin('/admin/emergency/incidents');
    expect(await screen.findByRole('heading', { name: 'SOS-ABC123' })).toBeInTheDocument();
    expect(screen.getByRole('article')).toHaveTextContent(/Recurring occurrence\s+ride-occ…/);
    expect(screen.getByText('Passenger requested help')).toBeInTheDocument();
    expect(mocks.apiRequest).toHaveBeenCalledWith('admin/emergency/incidents?limit=30&offset=0');
  });

  it('submits server-side status and exact-reference filters', async () => {
    mocks.apiRequest.mockResolvedValue({ items: [], total: 0, limit: 30, offset: 0 });
    renderAdmin('/admin/emergency/incidents');
    await userEvent.selectOptions(await screen.findByLabelText('Status'), 'acknowledged');
    await userEvent.type(screen.getByLabelText('Incident reference (exact)'), 'SOS-ABC123');
    await userEvent.click(screen.getByRole('button', { name: 'Search incidents' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('admin/emergency/incidents?limit=30&offset=0&status=acknowledged&reference=SOS-ABC123'));
  });

  it('shows full available detail and actor-attributed transition history', async () => {
    mocks.apiRequest.mockResolvedValue(incident);
    renderAdmin('/admin/emergency/incidents/incident-1234');
    expect(await screen.findByText('Passenger requested help')).toBeInTheDocument();
    expect(screen.getByText(/Passenger identity is not returned/)).toBeInTheDocument();
    expect(screen.getByText(/37\.700000, -122\.400000/)).toBeInTheDocument();
    expect(screen.getByText('SOS activated')).toBeInTheDocument();
    expect(screen.getByText('user-act…')).toBeInTheDocument();
    expect(screen.getByText(/Coordinates supplied with the incident; this is not live GPS/)).toBeInTheDocument();
  });

  it('acknowledges an active incident using the existing admin status endpoint', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => path.endsWith('/status') && init?.method === 'PATCH' ? { ...incident, status: 'acknowledged' } : incident);
    renderAdmin('/admin/emergency/incidents/incident-1234');
    await userEvent.click(await screen.findByRole('button', { name: 'Acknowledge incident' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('admin/emergency/incidents/incident-1234/status', expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ status: 'acknowledged' }) })));
  });

  it('requires a resolution reason and asks for confirmation before resolving', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => path.endsWith('/status') && init?.method === 'PATCH' ? { ...incident, status: 'resolved' } : incident);
    renderAdmin('/admin/emergency/incidents/incident-1234');
    const resolveButton = await screen.findByRole('button', { name: 'Resolve incident' });
    expect(resolveButton).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Resolution reason (required)'), 'Passenger safe; response completed');
    await userEvent.click(resolveButton);
    expect(await screen.findByRole('alertdialog', { name: 'Resolve this incident?' })).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalledWith(expect.stringMatching(/\/status$/), expect.anything());
    await userEvent.click(screen.getByRole('button', { name: 'Confirm resolution' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('admin/emergency/incidents/incident-1234/status', expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ status: 'resolved', reason: 'Passenger safe; response completed' }) })));
  });

  it('shows an empty state and rejects a reference shorter than the backend minimum', async () => {
    mocks.apiRequest.mockResolvedValue({ items: [], total: 0, limit: 30, offset: 0 });
    renderAdmin('/admin/emergency/incidents');
    expect(await screen.findByRole('heading', { name: 'No matching incidents' })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Incident reference (exact)'), 'SOS');
    await userEvent.click(screen.getByRole('button', { name: 'Search incidents' }));
    expect(screen.getByText('Enter at least four characters.')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalledWith(expect.stringContaining('reference='));
  });

  it('pages through incidents with the backend limit and offset', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => {
      const offset = Number(new URL('http://local/' + path).searchParams.get('offset'));
      return { items: [{ ...incident, id: `incident-${offset}`, incident_reference: `SOS-${offset}` }], total: 60, limit: 30, offset };
    });
    renderAdmin('/admin/emergency/incidents');
    expect(await screen.findByRole('heading', { name: 'SOS-0' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByRole('heading', { name: 'SOS-30' })).toBeInTheDocument();
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('admin/emergency/incidents?limit=30&offset=30'));
  });

  it('ignores a second acknowledge click while the first request is in flight', async () => {
    let statusCalls = 0;
    let finish: (value: unknown) => void = () => undefined;
    mocks.apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path.endsWith('/status') && init?.method === 'PATCH') {
        statusCalls += 1;
        return new Promise((resolve) => { finish = resolve; });
      }
      return Promise.resolve(incident);
    });
    renderAdmin('/admin/emergency/incidents/incident-1234');
    const button = await screen.findByRole('button', { name: 'Acknowledge incident' });
    await userEvent.click(button);
    await userEvent.click(button);
    expect(statusCalls).toBe(1);
    finish({ ...incident, status: 'acknowledged' });
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Acknowledge incident' })).not.toBeInTheDocument());
  });

  it('shows the backend status and validation messages', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path.endsWith('/status') && init?.method === 'PATCH') {
        throw new ApiRequestError('Invalid emergency incident status transition.', {}, 409);
      }
      return incident;
    });
    renderAdmin('/admin/emergency/incidents/incident-1234');
    await userEvent.click(await screen.findByRole('button', { name: 'Acknowledge incident' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid emergency incident status transition.');

    cleanup();
    vi.clearAllMocks();
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path.endsWith('/status') && init?.method === 'PATCH') {
        throw new ApiRequestError('Please correct the highlighted fields.', { reason: 'Resolution reason must be 500 characters or fewer.' }, 422);
      }
      return incident;
    });
    renderAdmin('/admin/emergency/incidents/incident-1234');
    await userEvent.type(await screen.findByLabelText('Resolution reason (required)'), 'Passenger is safe');
    await userEvent.click(screen.getByRole('button', { name: 'Resolve incident' }));
    await userEvent.click(screen.getByRole('button', { name: 'Confirm resolution' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Please correct the highlighted fields. Resolution reason must be 500 characters or fewer.');
    expect(screen.getByRole('alertdialog', { name: 'Resolve this incident?' })).toBeInTheDocument();
  });

  it('handles list errors with retry and keeps the pages admin-only', async () => {
    mocks.apiRequest.mockRejectedValue(new Error('Service unavailable'));
    renderAdmin('/admin/emergency/incidents');
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
    cleanup();
    vi.clearAllMocks();
    mocks.auth.user = { id: 'passenger-1', full_name: 'Passenger', roles: ['passenger'] };
    renderAdmin('/admin/emergency/incidents');
    expect(await screen.findByText('Dashboard fallback')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
    cleanup();
    mocks.auth.user = { id: 'driver-1', full_name: 'Driver', roles: ['driver'] };
    renderAdmin('/admin/emergency/incidents/incident-1234');
    expect(await screen.findByText('Dashboard fallback')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
    cleanup();
    mocks.auth.user = null;
    renderAdmin('/admin/emergency/incidents');
    expect(await screen.findByText('Sign in fallback')).toBeInTheDocument();
  });

  it('states when status history was not recorded', async () => {
    mocks.apiRequest.mockResolvedValue({ ...incident, status_history: [], latitude: null, longitude: null, driver_profile_id: null });
    renderAdmin('/admin/emergency/incidents/incident-1234');
    expect(await screen.findByRole('heading', { name: 'No status history recorded' })).toBeInTheDocument();
    expect(screen.getByText('Not assigned or not available')).toBeInTheDocument();
    expect(screen.queryByText(/Coordinates supplied with the incident/)).not.toBeInTheDocument();
  });
});
