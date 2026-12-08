import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AccessibilityProfilePage } from './AccessibilityProfilePage';

const mocks = vi.hoisted(() => ({ apiRequest: vi.fn() }));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ apiRequest: mocks.apiRequest }),
}));

const profile = {
  assistance_preference: 'independent' as const,
  assistance_instructions: null,
  interface_mode: 'standard' as const,
  accessibility_requirements: [],
};

afterEach(() => { cleanup(); vi.clearAllMocks(); });
beforeEach(() => {
  mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path === 'users/me/passenger-profile' && init?.method === 'PATCH') {
      const body = JSON.parse(String(init.body));
      return { ...profile, ...body };
    }
    return profile;
  });
});

describe('accessibility profile editing', () => {
  it('collects a mobility device when wheelchair accessibility is selected', async () => {
    render(<AccessibilityProfilePage />);
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Wheelchair accessibility' }));
    fireEvent.change(screen.getByLabelText('Mobility device'), {
      target: { value: 'manual_wheelchair' },
    });
    await userEvent.click(screen.getByRole('button', { name: 'Save accommodation profile' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Accommodation preferences saved.');
    const request = mocks.apiRequest.mock.calls.find(
      ([path, init]) => path === 'users/me/passenger-profile' && init?.method === 'PATCH',
    );
    expect(request).toBeDefined();
    expect(JSON.parse(String(request?.[1]?.body))).toMatchObject({
      accessibility_requirements: [{
        need: 'wheelchair',
        mobility_device: 'manual_wheelchair',
        requires_wheelchair_access: true,
        requires_ramp: true,
      }],
    });
  });

  it('keeps a child account read-only while allowing an authorized guardian profile route', async () => {
    mocks.apiRequest.mockResolvedValue({ ...profile, interface_mode: 'child' });
    const { rerender } = render(<AccessibilityProfilePage />);
    expect(await screen.findByText(/guardian manages these preferences/i)).toBeInTheDocument();
    expect(screen.getByLabelText('Standard independence')).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Save accommodation profile' })).not.toBeInTheDocument();

    rerender(<AccessibilityProfilePage userId="child-1" />);
    await screen.findByRole('heading', { name: 'How can RideReady help?' });
    expect(mocks.apiRequest).toHaveBeenCalledWith('users/child-1/passenger-profile');
    expect(screen.getByLabelText('Standard independence')).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Save accommodation profile' })).toBeInTheDocument();
  });
});
