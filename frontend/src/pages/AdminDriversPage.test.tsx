import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { AdminDriversPage } from './AdminDriversPage';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  apiBlob: vi.fn(),
}));

vi.mock('../auth/AuthContext', () => ({ useAuth: () => mocks }));

const application = {
  profile: {
    id: 'driver-profile-1', legal_name: 'Alex Driver', address: '1 Demo Street', date_of_birth: '1990-01-01',
    licence_number: 'LIC-123', licence_issuing_country: 'US', licence_expiry: '2030-01-01', years_experience: 5,
    emergency_contact_name: 'Casey', emergency_contact_phone: '5550100', verification_status: 'pending',
    background_status: 'pending', review_feedback: null,
  },
  email: 'alex@example.test', phone_number: '5550101',
  documents: [{ id: 'document-1', document_type: 'driver_licence', status: 'pending', review_reason: null, file_size: 2048 }],
  vehicles: [{ id: 'vehicle-1', registration_number: 'ABC123', registration_region: 'CA', make: 'RideReady', model: 'Van', verification_status: 'pending', review_feedback: null, capabilities: ['wheelchair_ramp'] }],
  audit_history: [],
};

function renderPage() {
  return render(<MemoryRouter><AdminDriversPage /></MemoryRouter>);
}

describe('admin driver review', () => {
  beforeEach(() => {
    mocks.apiRequest.mockImplementation(async (path: string) => path === 'admin/drivers' ? [application] : {});
    vi.stubGlobal('confirm', vi.fn(() => true));
  });
  afterEach(() => { cleanup(); vi.clearAllMocks(); vi.unstubAllGlobals(); });

  it('groups driver, document, vehicle and audit information and confirms approval', async () => {
    renderPage();
    expect(await screen.findByRole('heading', { name: 'Driver information' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Approve driver' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Submitted documents' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Vehicles' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Approve driver' }));
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('does not perform an external identity or background check'));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(
      'admin/drivers/driver-profile-1/review',
      expect.objectContaining({ method: 'POST', body: expect.stringContaining('"verification_status":"verified"') }),
    ));
    expect(await screen.findByRole('status')).toHaveTextContent('Review decision saved.');
  });

  it('does not submit a review when the admin cancels confirmation', async () => {
    vi.stubGlobal('confirm', vi.fn(() => false));
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Approve driver' }));
    expect(mocks.apiRequest).not.toHaveBeenCalledWith('admin/drivers/driver-profile-1/review', expect.anything());
  });

  it('surfaces backend review failures as an alert', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'admin/drivers') return [application];
      if (path === 'admin/drivers/driver-profile-1/review' && init?.method === 'POST') throw new Error('Review service unavailable');
      return {};
    });
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Approve driver' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Review service unavailable');
  });
});
