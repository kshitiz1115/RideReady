import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NotificationBell } from './NotificationBell';
import { NotificationCenterPage, NotificationPreferencesPage } from './NotificationPages';

const mocks = vi.hoisted(() => ({ apiRequest: vi.fn(), auth: { user: { id: 'u1', roles: ['passenger'] } } }));
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ ...mocks.auth, apiRequest: mocks.apiRequest }) }));

const row = { id: 'n-1', category: 'assignment', event_type: 'assignment.assigned', title: 'Driver assigned', message: 'Your driver accepted the ride.', related_entity_type: 'booking', related_entity_id: 'b-1', read_at: null, created_at: '2026-12-01T10:00:00Z' };
function mount(path = '/notifications', page: React.ReactNode = <NotificationCenterPage />) {
  const query = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={query}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/notifications" element={page} /><Route path="/notifications/preferences" element={<NotificationPreferencesPage />} />
    <Route path="/journeys/:id" element={<p>Journey details route</p>} />
  </Routes></MemoryRouter></QueryClientProvider>);
}

beforeEach(() => mocks.apiRequest.mockReset());
afterEach(() => cleanup());

describe('notification centre', () => {
  it('shows notification history and a supported related booking link', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => String(path ?? '').startsWith('notifications?') ? { items: [row], total: 1, limit: 50, offset: 0 } : { unread_count: 1 });
    mount();
    expect(await screen.findByText('Driver assigned')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View related information' })).toHaveAttribute('href', '/journeys/b-1');
    expect(screen.getByText(/not live vehicle location/i)).toBeInTheDocument();
  });

  it('marks one item read and refreshes the list', async () => {
    let read = false;
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'notifications/n-1/read' && init?.method === 'PATCH') { read = true; return {}; }
      if (String(path ?? '').startsWith('notifications?')) return { items: [{ ...row, read_at: read ? '2026-12-02T10:00:00Z' : null }], total: 1, limit: 50, offset: 0 };
      return { unread_count: read ? 0 : 1 };
    });
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Mark as read' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('notifications/n-1/read', expect.objectContaining({ method: 'PATCH' })));
  });

  it('loads the next server page and returns to the previous page', async () => {
    const older = { ...row, id: 'n-51', title: 'Older update', created_at: '2026-11-01T10:00:00Z' };
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === 'notifications?limit=50&offset=50') return { items: [older], total: 51, limit: 50, offset: 50 };
      if (path === 'notifications?limit=50&offset=0') return { items: [row], total: 51, limit: 50, offset: 0 };
      return { unread_count: 1 };
    });
    const user = userEvent.setup(); mount();
    expect(await screen.findByText('Driver assigned')).toBeInTheDocument();
    expect(screen.getByText('Showing 1–50 of 51')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText('Older update')).toBeInTheDocument();
    expect(mocks.apiRequest).toHaveBeenCalledWith('notifications?limit=50&offset=50');
    await user.click(screen.getByRole('button', { name: 'Previous' }));
    expect(await screen.findByText('Driver assigned')).toBeInTheDocument();
  });

  it('renders unread count in the bell and opens the recent notification panel', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => String(path ?? '').startsWith('notifications?') ? { items: [row], total: 1, limit: 50, offset: 0 } : { unread_count: 2 });
    const user = userEvent.setup(); mount('/notifications', <NotificationBell />);
    const bell = await screen.findByRole('button', { name: 'Notifications, 2 unread' });
    await user.click(bell);
    expect(await screen.findByText('Your driver accepted the ride.')).toBeInTheDocument();
  });

  it('loads and persists preference changes from the API', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'notifications/preferences' && init?.method === 'PATCH') return { in_app_enabled: true, email_enabled: true, booking_updates: true, assignment_updates: true, billing_updates: true, reminders: false, updated_at: '2026-12-01T00:00:00Z' };
      return { in_app_enabled: true, email_enabled: false, booking_updates: true, assignment_updates: true, billing_updates: true, reminders: true, updated_at: '2026-12-01T00:00:00Z' };
    });
    const user = userEvent.setup(); mount('/notifications/preferences', <NotificationPreferencesPage />);
    const reminders = await screen.findByRole('checkbox', { name: /ride reminders/i });
    await user.click(reminders);
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith('notifications/preferences', expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ reminders: false }) })));
    expect(screen.getByText(/does not confirm email delivery/i)).toBeInTheDocument();
  });
});
