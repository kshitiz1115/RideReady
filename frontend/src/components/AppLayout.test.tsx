import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AppLayout } from './AppLayout';

const mocks = vi.hoisted(() => ({
  user: { id: 'passenger-1', full_name: 'Avery Passenger', roles: ['passenger'] as string[] } as { id: string; full_name: string; roles: string[] } | null,
  logout: vi.fn(),
}));

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ user: mocks.user, logout: mocks.logout }) }));
vi.mock('../features/notifications/NotificationBell', () => ({ NotificationBell: () => <button type="button">Notifications</button> }));

function renderLayout() {
  return render(<MemoryRouter initialEntries={['/']}>
    <Routes><Route element={<AppLayout />}><Route index element={<p>Home content</p>} /><Route path="journeys" element={<p>Journeys content</p>} /></Route></Routes>
  </MemoryRouter>);
}

describe('responsive application navigation', () => {
  beforeEach(() => {
    mocks.user = { id: 'passenger-1', full_name: 'Avery Passenger', roles: ['passenger'] };
    mocks.logout.mockReset();
  });
  afterEach(() => { cleanup(); });

  it('opens the mobile disclosure, focuses its first link, and returns focus on Escape', async () => {
    renderLayout();
    const user = userEvent.setup();
    const toggle = screen.getByRole('button', { name: 'Open navigation menu' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await user.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    const home = screen.getByRole('link', { name: 'Home' });
    await waitFor(() => expect(home).toHaveFocus());
    await user.keyboard('{Escape}');
    expect(screen.getByRole('button', { name: 'Open navigation menu' })).toHaveFocus();
  });

  it('keeps role-specific destinations in the menu without exposing admin links to passengers', async () => {
    renderLayout();
    const user = userEvent.setup();
    const toggle = screen.getByRole('button', { name: 'Open navigation menu' });
    await user.click(toggle);
    expect(screen.getByRole('link', { name: 'My journeys' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Book a ride' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Operations' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'My journeys' }));
    expect(screen.getByRole('button', { name: 'Open navigation menu' })).toHaveFocus();
  });
});
