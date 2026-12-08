import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../auth/AuthContext';
import { ProtectedRoute } from '../components/ProtectedRoute';
import { LoginPage } from './LoginPage';
import { RegisterPage } from './RegisterPage';
import { DriverPortalPage } from './DriverPortalPage';
import { AdminDriversPage } from './AdminDriversPage';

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
          <Route element={<ProtectedRoute />}><Route path="/driver" element={<DriverPortalPage />} /></Route>
          <Route element={<ProtectedRoute roles={['admin']} />}><Route path="/admin/drivers" element={<AdminDriversPage />} /></Route>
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

  it('shows the server phone validation beside the phone field without echoing form data', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(jsonResponse({ detail: 'No session.' }, 401))
      .mockResolvedValueOnce(jsonResponse({ error: { code: 'validation_error', message: 'Please correct the highlighted fields.', fields: { phone_number: 'Enter a valid phone number in international format.' } } }, 422)));
    const user = userEvent.setup();
    renderAuth('/register');
    await user.type(screen.getByLabelText('Full name'), 'Avery Passenger');
    await user.type(screen.getByLabelText('Email'), 'avery@example.com');
    await user.type(screen.getByLabelText('Phone number'), '+149999999999');
    await user.type(screen.getByLabelText('Password', { selector: 'input' }), 'MobilitySecure!2026');
    await user.type(screen.getByLabelText('Confirm password'), 'MobilitySecure!2026');
    await user.click(screen.getByRole('button', { name: /create passenger account/i }));
    expect(await screen.findByText('Enter a valid phone number in international format.')).toBeInTheDocument();
    expect(screen.getByLabelText('Phone number')).toHaveAttribute('aria-invalid', 'true');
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

  it('lets a signed-in passenger submit an application without assigning driver privileges', async () => {
    const profile = {
      id: 'e3444f33-41a0-44cb-9c7a-c1c0ba925253', user_id: account.id, legal_name: 'Avery Passenger',
      address: '20 Main Street, Sample City', date_of_birth: '1988-07-12', licence_number: 'LIC123456',
      licence_issuing_country: 'US', licence_expiry: '2030-08-01', years_experience: 12,
      emergency_contact_name: 'Sam Passenger', emergency_contact_phone: '+14155550124',
      verification_status: 'pending', background_status: 'pending', review_feedback: null,
      is_available: false, unavailable_until: null, availability_schedules: [],
    };
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(jsonResponse(tokens))
      .mockResolvedValueOnce(jsonResponse(account))
      .mockResolvedValueOnce(jsonResponse({ detail: 'Application was not found.' }, 404))
      .mockResolvedValueOnce(jsonResponse(profile, 201))
      .mockResolvedValueOnce(jsonResponse(profile))
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(jsonResponse([])));
    const user = userEvent.setup();
    renderAuth('/driver');
    await screen.findByRole('heading', { name: 'Apply to become a driver' });
    await user.type(screen.getByLabelText('Full legal name'), 'Avery Passenger');
    await user.type(screen.getByLabelText('Home address'), '20 Main Street, Sample City');
    await user.type(screen.getByLabelText('Date of birth'), '1988-07-12');
    await user.type(screen.getByLabelText('Driving licence number'), 'LIC123456');
    await user.type(screen.getByLabelText(/Licence issuing country/), 'US');
    await user.type(screen.getByLabelText('Licence expiry'), '2030-08-01');
    await user.clear(screen.getByLabelText('Years of driving experience'));
    await user.type(screen.getByLabelText('Years of driving experience'), '12');
    await user.type(screen.getByLabelText('Emergency contact name'), 'Sam Passenger');
    await user.type(screen.getByLabelText('Emergency contact phone'), '+14155550124');
    await user.click(screen.getByRole('button', { name: 'Submit driver application' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Driver privileges are granted only after administrator approval.');
  });

  it('blocks an authenticated passenger from the admin driver dashboard', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(jsonResponse(tokens))
      .mockResolvedValueOnce(jsonResponse(account)));
    renderAuth('/admin/drivers');
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Private dashboard' })).toBeInTheDocument());
  });

  it('shows pending driver details to administrators and supports approval actions', async () => {
    vi.stubGlobal('confirm', vi.fn(() => true));
    const administrator = { ...account, roles: ['admin'] };
    const application = {
      profile: {
        id: 'e3444f33-41a0-44cb-9c7a-c1c0ba925253', legal_name: 'Avery Passenger', address: '20 Main Street',
        date_of_birth: '1988-07-12', licence_number: 'LIC123456', licence_issuing_country: 'US', licence_expiry: '2030-08-01',
        years_experience: 12, emergency_contact_name: 'Sam Passenger', emergency_contact_phone: '+14155550124',
        verification_status: 'pending', background_status: 'pending', review_feedback: null,
      }, email: 'avery@example.com', phone_number: '+14155550100', documents: [], vehicles: [], audit_history: [],
    };
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(jsonResponse(tokens))
      .mockResolvedValueOnce(jsonResponse(administrator))
      .mockResolvedValueOnce(jsonResponse([application]))
      .mockResolvedValueOnce(jsonResponse(application.profile))
      .mockResolvedValueOnce(jsonResponse([])));
    const user = userEvent.setup();
    renderAuth('/admin/drivers');
    expect(await screen.findByRole('heading', { name: 'Avery Passenger' })).toBeInTheDocument();
    expect(screen.getByText(/avery@example.com/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Approve driver' }));
    expect(await screen.findByRole('heading', { name: 'No driver applications' })).toBeInTheDocument();
  });
});
