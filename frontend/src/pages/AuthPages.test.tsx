import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../auth/AuthContext';
import { ProtectedRoute } from '../components/ProtectedRoute';
import { LoginPage } from './LoginPage';
import { RegisterPage } from './RegisterPage';

const account = {
  id: 'f2f3123f-9ac1-4b70-9b51-034f73fd2212', full_name: 'Avery Passenger',
  email: 'avery@example.com', phone_number: '+14155550100', status: 'active', roles: ['passenger'],
  passenger_profile: { id: 'c9c78f9b-f9da-4d7d-871b-e08ce161ea31', assistance_preference: 'independent',
    assistance_instructions: null, accessibility_requirements: [] },
};
const tokens = { access_token: 'short-access-token', token_type: 'bearer', expires_in: 600 };

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

function renderAuth(initialPath: string) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route element={<ProtectedRoute roles={['passenger']} />}>
            <Route path="/dashboard" element={<h1>Private dashboard</h1>} />
          </Route>
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('authentication screens', () => {
  it('logs in and opens the protected passenger dashboard', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse({ detail: 'Refresh session is unavailable.' }, 401))
      .mockResolvedValueOnce(jsonResponse(tokens))
      .mockResolvedValueOnce(jsonResponse(account));
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    renderAuth('/dashboard');
    await screen.findByRole('heading', { name: 'Sign in to your space.' });
    await user.type(screen.getByLabelText('Email'), 'avery@example.com');
    await user.type(screen.getByLabelText('Password'), 'MobilitySecure!2026');
    await user.click(screen.getByRole('button', { name: /sign in/i }));
    expect(await screen.findByRole('heading', { name: 'Private dashboard' })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('validates matching strong passwords before submitting registration', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(jsonResponse({ detail: 'No session.' }, 401));
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    renderAuth('/register');
    await user.type(screen.getByLabelText('Full name'), 'Avery Passenger');
    await user.type(screen.getByLabelText('Email'), 'avery@example.com');
    await user.type(screen.getByLabelText('Phone number'), '+14155550100');
    await user.type(screen.getByLabelText('Password', { selector: 'input' }), 'MobilitySecure!2026');
    await user.type(screen.getByLabelText('Confirm password'), 'MobilitySecure!2027');
    await user.click(screen.getByRole('button', { name: /create passenger account/i }));
    expect(screen.getByRole('alert')).toHaveTextContent('Passwords do not match.');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('registers, signs in, and opens the authenticated dashboard', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(jsonResponse({ detail: 'No session.' }, 401))
      .mockResolvedValueOnce(jsonResponse(account, 201))
      .mockResolvedValueOnce(jsonResponse(tokens))
      .mockResolvedValueOnce(jsonResponse(account)));
    const user = userEvent.setup();
    renderAuth('/register');
    await user.type(screen.getByLabelText('Full name'), 'Avery Passenger');
    await user.type(screen.getByLabelText('Email'), 'avery@example.com');
    await user.type(screen.getByLabelText('Phone number'), '+14155550100');
    await user.type(screen.getByLabelText('Password', { selector: 'input' }), 'MobilitySecure!2026');
    await user.type(screen.getByLabelText('Confirm password'), 'MobilitySecure!2026');
    await user.click(screen.getByRole('button', { name: /create passenger account/i }));
    expect(await screen.findByRole('heading', { name: 'Private dashboard' })).toBeInTheDocument();
  });

  it('shows validation errors for malformed login credentials', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(jsonResponse({ detail: 'No session.' }, 401)));
    renderAuth('/login');
    await screen.findByRole('heading', { name: 'Sign in to your space.' });
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'invalid' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'x' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Enter a valid email address'));
  });
});
