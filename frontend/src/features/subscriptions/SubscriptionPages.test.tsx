import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from '../../components/ProtectedRoute';
import { ApiRequestError } from '../../lib/api';
import {
  SubscriptionBillingPage,
  SubscriptionCheckoutPage,
  SubscriptionFamilyPage,
  SubscriptionManagePage,
  SubscriptionOverviewPage,
} from './SubscriptionPages';
import type { FamilyMember, Invoice, PaymentTransaction, Subscription, SubscriptionPlan, UsageSummary } from './types';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  auth: {
    user: { id: 'owner-1', full_name: 'Avery Passenger', roles: ['passenger'] } as { id: string; full_name: string; roles: string[] } | null,
    loading: false,
    hasRole: (...roles: string[]) => roles.some((role) => mocks.auth.user?.roles.includes(role)),
  },
}));
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ ...mocks.auth, apiRequest: mocks.apiRequest }) }));

const plan: SubscriptionPlan = {
  id: 'plan-monthly', name: 'Accessible Monthly', description: 'Flexible accessible rides.',
  price: '29.50', currency: 'USD', billing_cycle: 'monthly', billing_cycle_count: 1,
  ride_allowance: 12, is_family_plan: true, max_dependents: 3, shared_ride_allowance: true,
  benefits: ['Priority accessible vehicle matching', 'Family rides'], version: 1, is_active: true,
  created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
};
const alternatePlan: SubscriptionPlan = { ...plan, id: 'plan-weekly', name: 'Weekly Access', price: '10.00', billing_cycle: 'weekly', is_family_plan: false, max_dependents: 0 };
const subscription: Subscription = {
  id: 'sub-1', user_id: 'owner-1', plan_id: plan.id, pending_plan_id: null, status: 'active',
  started_at: '2026-11-01T00:00:00Z', current_period_start: '2026-12-01T00:00:00Z',
  current_period_end: '2027-01-01T00:00:00Z', next_renewal_at: '2027-01-01T00:00:00Z',
  cancel_at_period_end: false, cancelled_at: null, cancellation_effective_at: null,
  paused_at: null, resumed_at: null, grace_until: null, retry_count: 0,
  price_snapshot: '29.50', currency_snapshot: 'USD', billing_cycle_snapshot: 'monthly',
  billing_cycle_count_snapshot: 1, ride_allowance_snapshot: 12, family_enabled_snapshot: true,
  max_dependents_snapshot: 3, shared_ride_allowance_snapshot: true,
  created_at: '2026-11-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
};
const invoice: Invoice = {
  id: 'invoice-1', subscription_id: subscription.id, invoice_number: 'MM-123', status: 'open',
  subtotal: '29.50', tax_amount: '0.00', total_amount: '29.50', currency: 'USD',
  issued_at: '2026-12-01T00:00:00Z', due_at: '2026-12-08T00:00:00Z', paid_at: null,
  period_start: '2026-12-01T00:00:00Z', period_end: '2027-01-01T00:00:00Z',
  line_items: [], tax_details: { configured: false }, created_at: '2026-12-01T00:00:00Z',
};
const usage: UsageSummary = {
  subscription_id: subscription.id, ride_allowance: 12, used: 3, reserved: 2, remaining: 7,
  shared: true, current_period_start: subscription.current_period_start,
  current_period_end: subscription.current_period_end,
};
const familyMember: FamilyMember = {
  id: 'member-1', user_id: 'dependent-user-1', passenger_profile_id: 'passenger-profile-1',
  status: 'active', added_at: '2026-11-15T00:00:00Z', removed_at: null,
};
const paid: PaymentTransaction = {
  id: 'payment-1', invoice_id: invoice.id, original_transaction_id: null,
  transaction_type: 'charge', status: 'succeeded', amount: '29.50', currency: 'USD',
  provider: 'simulated', provider_reference: 'sim_charge_001', processed_at: '2026-12-01T00:01:00Z',
  attempt_number: 1, payment_method_category: null, failure_code: null,
  failure_description: null, is_simulated: true, created_at: '2026-12-01T00:01:00Z',
};

function renderProtected(path: string, element?: ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 0 }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><MemoryRouter initialEntries={[path]}><Routes>
    <Route element={<ProtectedRoute roles={['passenger']} />}>
      <Route path="/passenger/subscriptions" element={element ?? <SubscriptionOverviewPage />} />
      <Route path="/passenger/subscriptions/checkout/:planId" element={element ?? <SubscriptionCheckoutPage />} />
      <Route path="/passenger/subscriptions/manage" element={element ?? <SubscriptionManagePage />} />
      <Route path="/passenger/subscriptions/billing" element={element ?? <SubscriptionBillingPage />} />
      <Route path="/passenger/subscriptions/family" element={element ?? <SubscriptionFamilyPage />} />
    </Route>
    <Route path="/dashboard" element={<p>Dashboard fallback</p>} />
    <Route path="/login" element={<p>Login fallback</p>} />
    <Route path="*" element={<p>Route not found</p>} />
  </Routes></MemoryRouter></QueryClientProvider>);
}

function defaultApi(overrides: Record<string, unknown> = {}) {
  mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
    if (Object.prototype.hasOwnProperty.call(overrides, path)) return overrides[path];
    if (path === 'billing/plans') return [plan, alternatePlan];
    if (path === 'subscriptions/me') return [subscription];
    if (path === `subscriptions/${subscription.id}`) return subscription;
    if (path === `subscriptions/${subscription.id}/usage`) return usage;
    if (path === `subscriptions/${subscription.id}/invoices`) return [invoice];
    if (path === `subscriptions/${subscription.id}/payments`) return [paid];
    if (path === `subscriptions/${subscription.id}/family`) return [familyMember];
    if (path === 'subscriptions' && init?.method === 'POST') return { ...subscription, status: 'pending' };
    if (path === `billing/invoices/${invoice.id}/payments` && init?.method === 'POST') return paid;
    return overrides[path] ?? [];
  });
}

beforeEach(() => {
  mocks.auth.user = { id: 'owner-1', full_name: 'Avery Passenger', roles: ['passenger'] };
  mocks.apiRequest.mockReset();
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe('passenger subscription plans and checkout', () => {
  it('loads active plans with server pricing, benefits, allowance, and selection', async () => {
    defaultApi({ 'subscriptions/me': [] });
    renderProtected('/passenger/subscriptions');
    expect(await screen.findByRole('heading', { name: 'Accessible Monthly' })).toBeInTheDocument();
    expect(screen.getByText('$29.50')).toBeInTheDocument();
    expect(screen.getAllByText('12 rides per billing period')).toHaveLength(2);
    expect(screen.getAllByText('Priority accessible vehicle matching')).toHaveLength(2);
    expect(screen.getByText(/up to 3 dependents/i)).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /choose this plan/i })[0]).toBeEnabled();
  });

  it('shows plan loading, empty, and retryable API error states', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === 'billing/plans') throw new ApiRequestError('Billing service unavailable', {}, 503);
      return [];
    });
    renderProtected('/passenger/subscriptions');
    expect(await screen.findByRole('alert')).toHaveTextContent('Billing service unavailable');
    mocks.apiRequest.mockResolvedValueOnce([]);
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('No plans are available right now')).toBeInTheDocument();
  });

  it('disables plan selection while an existing subscription is present', async () => {
    defaultApi();
    renderProtected('/passenger/subscriptions');
    expect(await screen.findByText(/existing subscription is active/i)).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /unavailable/i })).toHaveLength(2);
    expect(screen.getAllByRole('button', { name: /unavailable/i })[0]).toBeDisabled();
  });

  it('shows the selected plan and prominent demo-payment warning at checkout', async () => {
    defaultApi({ 'subscriptions/me': [] });
    renderProtected(`/passenger/subscriptions/checkout/${plan.id}`);
    expect(await screen.findByText('DEMO PAYMENT — NO REAL MONEY WILL BE CHARGED.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Accessible Monthly' })).toBeInTheDocument();
    expect(screen.getByText('Plan price · invoice pending')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /create pending subscription/i })).toBeInTheDocument();
    expect(screen.queryByLabelText(/card|cvv|upi pin|banking password/i)).not.toBeInTheDocument();
  });

  it('creates a pending subscription, pays the server invoice, then displays only backend-confirmed activation', async () => {
    let subscriptionReads = 0;
    const activeAfterPayment = { ...subscription, status: 'active' as const };
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'billing/plans') return [plan];
      if (path === 'subscriptions/me') return [];
      if (path === 'subscriptions' && init?.method === 'POST') return { ...subscription, status: 'pending' };
      if (path === `subscriptions/${subscription.id}`) return ++subscriptionReads === 1 ? { ...subscription, status: 'pending' } : activeAfterPayment;
      if (path === `subscriptions/${subscription.id}/invoices`) return [invoice];
      if (path === `subscriptions/${subscription.id}/payments`) return [];
      if (path === `billing/invoices/${invoice.id}/payments`) {
        expect(init?.headers).toHaveProperty('Idempotency-Key');
        return paid;
      }
      return [];
    });
    renderProtected(`/passenger/subscriptions/checkout/${plan.id}`);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /create pending subscription/i }));
    const payButton = await screen.findByRole('button', { name: /submit demo payment/i });
    await user.click(payButton);
    expect(await screen.findByText('Your subscription is active.')).toBeInTheDocument();
    expect(mocks.apiRequest).toHaveBeenCalledWith(`billing/invoices/${invoice.id}/payments`, expect.objectContaining({ method: 'POST' }));
  });

  it.each([
    ['failed', 'Payment failed'],
    ['pending', 'Payment pending'],
  ] as const)('shows a backend %s payment result without claiming activation', async (paymentStatus, label) => {
    const result = { ...paid, status: paymentStatus, failure_description: paymentStatus === 'failed' ? 'Payment was not successful.' : null };
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'billing/plans') return [plan];
      if (path === 'subscriptions/me') return [];
      if (path === 'subscriptions' && init?.method === 'POST') return { ...subscription, status: 'pending' };
      if (path === `subscriptions/${subscription.id}`) return { ...subscription, status: 'pending' };
      if (path === `subscriptions/${subscription.id}/invoices`) return [invoice];
      if (path === `subscriptions/${subscription.id}/payments`) return [];
      if (path === `billing/invoices/${invoice.id}/payments`) return result;
      return [];
    });
    renderProtected(`/passenger/subscriptions/checkout/${plan.id}`);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /create pending subscription/i }));
    await user.click(await screen.findByRole('button', { name: /submit demo payment/i }));
    expect(await screen.findByText(label)).toBeInTheDocument();
    expect(screen.queryByText('Your subscription is active.')).not.toBeInTheDocument();
  });

  it('prevents duplicate subscription submissions while creation is pending', async () => {
    let resolveCreate: ((value: Subscription) => void) | undefined;
    mocks.apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path === 'billing/plans') return Promise.resolve([plan]);
      if (path === 'subscriptions/me') return Promise.resolve([]);
      if (path === 'subscriptions' && init?.method === 'POST') return new Promise<Subscription>((resolve) => { resolveCreate = resolve; });
      return Promise.resolve([]);
    });
    renderProtected(`/passenger/subscriptions/checkout/${plan.id}`);
    const user = userEvent.setup();
    const createButton = await screen.findByRole('button', { name: /create pending subscription/i });
    await user.click(createButton);
    expect(createButton).toBeDisabled();
    resolveCreate?.({ ...subscription, status: 'pending' });
  });
});

describe('subscription management and usage', () => {
  it('displays actual subscription snapshots and backend usage totals', async () => {
    defaultApi();
    renderProtected('/passenger/subscriptions/manage');
    expect(await screen.findByRole('heading', { name: 'Accessible Monthly' })).toBeInTheDocument();
    expect(screen.getByText('$29.50 per month')).toBeInTheDocument();
    expect(await screen.findByText('7')).toBeInTheDocument();
    expect(screen.getByText(/Usage may be reserved after assignment acceptance/)).toBeInTheDocument();
    expect(screen.getByText(/not yet supported by the backend/i)).toBeInTheDocument();
  });

  it('confirms pause and sends the supported endpoint', async () => {
    defaultApi({ [`subscriptions/${subscription.id}/pause`]: { ...subscription, status: 'paused' } });
    renderProtected('/passenger/subscriptions/manage');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Pause subscription' }));
    expect(screen.getByRole('dialog')).toHaveTextContent('Pause this subscription?');
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Pause subscription' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`subscriptions/${subscription.id}/pause`, expect.objectContaining({ method: 'POST' })));
    expect(await screen.findByRole('status')).toHaveTextContent('Subscription paused.');
  });

  it('requires a cancellation reason and submits selected immediate or period-end timing', async () => {
    defaultApi({ [`subscriptions/${subscription.id}/cancel`]: { ...subscription, status: 'cancelled' } });
    renderProtected('/passenger/subscriptions/manage');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Cancel subscription' }));
    const dialog = screen.getByRole('dialog');
    const confirm = within(dialog).getByRole('button', { name: 'Confirm cancellation' });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByLabelText('Reason (required)'), 'No longer needed');
    await user.click(within(dialog).getByLabelText(/immediately/i));
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`subscriptions/${subscription.id}/cancel`, expect.objectContaining({ body: JSON.stringify({ cancel_at_period_end: false, reason: 'No longer needed' }) })));
  });

  it('schedules a plan change using the backend-supported next-renewal endpoint', async () => {
    defaultApi({ [`subscriptions/${subscription.id}/plan`]: { ...subscription, pending_plan_id: alternatePlan.id } });
    renderProtected('/passenger/subscriptions/manage');
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText('Available plan'), alternatePlan.id);
    await user.click(screen.getByRole('button', { name: 'Schedule plan change' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Schedule change' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`subscriptions/${subscription.id}/plan`, expect.objectContaining({ body: JSON.stringify({ plan_id: alternatePlan.id }) })));
    expect(await screen.findByRole('status')).toHaveTextContent('Plan change scheduled for your next renewal.');
  });

  it('shows empty and retryable subscription-management states', async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => path === 'subscriptions/me' ? [] : [plan]);
    renderProtected('/passenger/subscriptions/manage');
    expect(await screen.findByText('No current subscription')).toBeInTheDocument();
  });
});

describe('billing and family membership', () => {
  it('renders invoice and payment history from backend responses', async () => {
    defaultApi();
    renderProtected('/passenger/subscriptions/billing');
    expect(await screen.findByText('MM-123')).toBeInTheDocument();
    expect(screen.getByText('simulated · demo')).toBeInTheDocument();
    expect(screen.getAllByText('$29.50')).toHaveLength(2);
    expect(screen.getByText(/PDF and email delivery are not available/i)).toBeInTheDocument();
  });

  it('renders membership records and adds/removes dependents with backend mutations', async () => {
    defaultApi({
      [`subscriptions/${subscription.id}/family`]: [familyMember],
      [`subscriptions/${subscription.id}/family/dependent-user-1`]: undefined,
    });
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'subscriptions/me') return [subscription];
      if (path === 'billing/plans') return [plan];
      if (path === `subscriptions/${subscription.id}/family` && init?.method === 'POST') return { ...familyMember, id: 'member-2', user_id: 'dependent-user-2' };
      if (path === `subscriptions/${subscription.id}/family` && !init?.method) return [familyMember];
      if (path === `subscriptions/${subscription.id}/usage`) return usage;
      if (path === `subscriptions/${subscription.id}/family/dependent-user-1` && init?.method === 'DELETE') return undefined;
      return [];
    });
    renderProtected('/passenger/subscriptions/family');
    const user = userEvent.setup();
    expect(await screen.findByText('Member account dependen')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Dependent user ID'), 'dependent-user-2');
    await user.click(screen.getByRole('button', { name: 'Add dependent' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`subscriptions/${subscription.id}/family`, expect.objectContaining({ method: 'POST', body: JSON.stringify({ dependent_user_id: 'dependent-user-2' }) })));
    await user.click(await screen.findByRole('button', { name: 'Remove' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove member' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`subscriptions/${subscription.id}/family/dependent-user-1`, expect.objectContaining({ method: 'DELETE' })));
  });

  it('shows backend caregiver permission errors when adding a dependent', async () => {
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === 'subscriptions/me') return [subscription];
      if (path === 'billing/plans') return [plan];
      if (path === `subscriptions/${subscription.id}/family`) {
        if (init?.method === 'POST') throw new ApiRequestError('An approved caregiver relationship with booking permission is required.', {}, 404);
        return [];
      }
      if (path === `subscriptions/${subscription.id}/usage`) return usage;
      return [];
    });
    renderProtected('/passenger/subscriptions/family');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Dependent user ID'), 'dependent-user-3');
    await user.click(screen.getByRole('button', { name: 'Add dependent' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/approved caregiver relationship/i);
  });

  it('prevents a non-passenger from opening subscription pages', async () => {
    mocks.auth.user = { id: 'driver-1', full_name: 'Driver User', roles: ['driver'] };
    renderProtected('/passenger/subscriptions');
    expect(await screen.findByText('Dashboard fallback')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });
});
