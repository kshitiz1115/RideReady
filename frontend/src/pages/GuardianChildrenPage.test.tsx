import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { GuardianChildrenPage } from './GuardianChildrenPage';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  user: { id: 'guardian-1', full_name: 'Casey Guardian', roles: ['caregiver'] },
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ apiRequest: mocks.apiRequest, user: mocks.user }),
}));

const children = [
  {
    relationship_id: 'relationship-1',
    permission_level: 'manage_bookings',
    child_user_id: 'child-1',
    child_name: 'Riley Child',
    interface_mode: 'child' as const,
  },
  {
    relationship_id: 'relationship-2',
    permission_level: 'view_only',
    child_user_id: 'child-2',
    child_name: 'Morgan Child',
    interface_mode: 'child' as const,
  },
  {
    relationship_id: 'relationship-3',
    permission_level: 'manage_profile',
    child_user_id: 'child-3',
    child_name: 'Jordan Child',
    interface_mode: 'child' as const,
  },
];

const booking = {
  id: '12345678-1111-4111-8111-123456789abc',
  status: 'requested' as const,
  scheduled_at: '2027-01-15T18:00:00Z',
  pickup_label: 'Home',
  pickup: { latitude: 37.7, longitude: -122.4 },
  dropoff_label: 'School',
  dropoff: { latitude: 37.8, longitude: -122.3 },
  passenger_count: 1,
  accessibility_requirements: [],
  special_assistance_instructions: null,
  notes: null,
  cancellation_reason: null,
  created_by_user_id: 'guardian-1',
};

function renderPage() {
  return render(<MemoryRouter><GuardianChildrenPage /></MemoryRouter>);
}

afterEach(() => { cleanup(); vi.clearAllMocks(); });
beforeEach(() => {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === 'users/me/caregiver-children') return children;
    if (path.includes('/bookings')) return [];
    return [];
  });
});

describe('guardian child journeys', () => {
  it('only loads bookings and offers booking actions for relationships with booking permission', async () => {
    renderPage();
    expect(await screen.findByText('Riley Child')).toBeInTheDocument();
    expect(screen.getByText('Morgan Child')).toBeInTheDocument();
    expect(screen.getByText('Jordan Child')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Book a ride for Riley Child' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Book a ride for Morgan Child' })).not.toBeInTheDocument();
    expect(screen.getAllByText('Booking access is not included in this caregiver relationship.')).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'Manage accessibility for Jordan Child' })).toHaveAttribute(
      'href',
      '/guardian/children/child-3/accessibility',
    );
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      'guardian/child-profiles/child-1/bookings',
    );
    expect(mocks.apiRequest).not.toHaveBeenCalledWith(
      'guardian/child-profiles/child-2/bookings',
    );
    expect(mocks.apiRequest).not.toHaveBeenCalledWith(
      'guardian/child-profiles/child-3/bookings',
    );
  });

  it('submits a child booking through the guardian endpoint and confirms who created it', async () => {
    let bookingListCalls = 0;
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'users/me/caregiver-children') return [children[0]];
      if (path === 'guardian/child-profiles/child-1/bookings' && init?.method === 'POST') return booking;
      if (path === 'guardian/child-profiles/child-1/bookings') {
        bookingListCalls += 1;
        return bookingListCalls === 1 ? [] : [booking];
      }
      return [];
    });
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Book a ride for Riley Child' }));

    await userEvent.type(screen.getByLabelText('Pickup location'), 'Home');
    fireEvent.change(screen.getByLabelText('Pickup latitude'), { target: { value: '37.7' } });
    fireEvent.change(screen.getByLabelText('Pickup longitude'), { target: { value: '-122.4' } });
    await userEvent.type(screen.getByLabelText('Drop-off location'), 'School');
    fireEvent.change(screen.getByLabelText('Drop-off latitude'), { target: { value: '37.8' } });
    fireEvent.change(screen.getByLabelText('Drop-off longitude'), { target: { value: '-122.3' } });
    const future = new Date(Date.now() + 60 * 60_000);
    future.setMinutes(future.getMinutes() - future.getTimezoneOffset());
    fireEvent.change(screen.getByLabelText('Pickup time'), {
      target: { value: future.toISOString().slice(0, 16) },
    });

    await userEvent.click(screen.getByRole('button', { name: 'Create child ride' }));
    expect(await screen.findByRole('status')).toHaveTextContent(
      'was created for Riley Child by Casey Guardian',
    );
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      'guardian/child-profiles/child-1/bookings',
      expect.objectContaining({ method: 'POST' }),
    );
    await waitFor(() => expect(screen.getByText('Home to School')).toBeInTheDocument());
    expect(screen.getByText('Created by guardian')).toBeInTheDocument();
  });
});
