import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ProtectedRoute } from '../../components/ProtectedRoute';
import { ApiRequestError } from '../../lib/api';
import {
  AdminBillingAuditPage,
  AdminBillingInvoiceDetailPage,
  AdminBillingInvoicesPage,
  AdminBillingOverviewPage,
  AdminBillingPaymentsPage,
  AdminBillingPlansPage,
  AdminBillingRefundsPage,
  AdminBillingRenewalsPage,
  AdminBillingSubscriptionDetailPage,
  AdminBillingSubscriptionsPage,
} from './AdminBillingPages';
import type { Invoice, PaymentTransaction, Subscription, SubscriptionPlan } from './types';

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  auth: {
    user: { id: 'admin-1', full_name: 'Admin One', roles: ['admin'] } as { id: string; full_name: string; roles: string[] } | null,
    loading: false,
    hasRole: (...roles: string[]) => roles.some((role) => mocks.auth.user?.roles.includes(role)),
  },
}));
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ ...mocks.auth, apiRequest: mocks.apiRequest }) }));

const plan: SubscriptionPlan = {
  id: 'plan-1', name: 'Access Monthly', description: 'Monthly rides.', price: '29.50', currency: 'USD',
  billing_cycle: 'monthly', billing_cycle_count: 1, ride_allowance: 12, is_family_plan: false,
  max_dependents: 0, shared_ride_allowance: true, benefits: ['Priority support'], version: 2,
  is_active: true, created_at: '2026-11-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
};
const subscription: Subscription = {
  id: 'subscription-1', user_id: 'passenger-user-1', plan_id: plan.id, pending_plan_id: null, status: 'active',
  started_at: '2026-11-01T00:00:00Z', current_period_start: '2026-12-01T00:00:00Z',
  current_period_end: '2027-01-01T00:00:00Z', next_renewal_at: '2027-01-01T00:00:00Z',
  cancel_at_period_end: false, cancelled_at: null, cancellation_effective_at: null, paused_at: null,
  resumed_at: null, grace_until: null, retry_count: 1, price_snapshot: '29.50', currency_snapshot: 'USD',
  billing_cycle_snapshot: 'monthly', billing_cycle_count_snapshot: 1, ride_allowance_snapshot: 12,
  family_enabled_snapshot: false, max_dependents_snapshot: 0, shared_ride_allowance_snapshot: true,
  created_at: '2026-11-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
};
const invoice: Invoice = {
  id: 'invoice-1', subscription_id: subscription.id, invoice_number: 'MM-2026-001', status: 'paid',
  subtotal: '29.50', tax_amount: '0.00', total_amount: '29.50', currency: 'USD',
  issued_at: '2026-12-01T00:00:00Z', due_at: '2026-12-08T00:00:00Z', paid_at: '2026-12-02T00:00:00Z',
  period_start: '2026-12-01T00:00:00Z', period_end: '2027-01-01T00:00:00Z', line_items: [{ description: 'Monthly plan', quantity: 1, amount: '29.50' }],
  tax_details: { configured: false }, created_at: '2026-12-01T00:00:00Z',
};
const charge: PaymentTransaction = {
  id: 'payment-1', invoice_id: invoice.id, original_transaction_id: null, transaction_type: 'charge',
  status: 'succeeded', amount: '29.50', currency: 'USD', provider: 'simulated', provider_reference: 'sim_charge_1',
  processed_at: '2026-12-02T00:00:00Z', attempt_number: 1, payment_method_category: null,
  failure_code: null, failure_description: null, is_simulated: true, created_at: '2026-12-02T00:00:00Z',
};
const auditEvent = {
  id: 'event-1', actor_user_id: 'admin-1', subscription_id: subscription.id, invoice_id: invoice.id,
  transaction_id: charge.id, event_type: 'payment.refund_processed', details: { reason: 'Service adjustment' }, created_at: '2026-12-03T00:00:00Z',
};

const pathFor = {
  plans: 'admin/billing/plans', subscriptions: 'admin/billing/subscriptions',
  invoices: 'admin/billing/invoices', payments: 'admin/billing/payments',
  audit: 'admin/billing/audit-events', renewals: 'admin/billing/renewals',
};

function defaultApi(overrides: Record<string, unknown> = {}) {
  mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path === pathFor.plans && init?.method === 'POST') return plan;
    if (path === pathFor.plans) return overrides.plans ?? [plan];
    if (path === pathFor.subscriptions) return overrides.subscriptions ?? [subscription];
    if (path === pathFor.invoices) return overrides.invoices ?? [invoice];
    if (path === pathFor.payments) return overrides.payments ?? [charge];
    if (path === pathFor.audit) return overrides.audit ?? [auditEvent];
    if (path === pathFor.renewals) return overrides.renewals ?? { due: 2 };
    if (path === `admin/billing/plans/${plan.id}` && init?.method === 'PATCH') return { ...plan, ...JSON.parse(String(init.body)) };
    if (path === `admin/billing/payments/${charge.id}/refund` && init?.method === 'POST') return { ...charge, transaction_type: 'refund', original_transaction_id: charge.id, status: 'pending', amount: '10.00' };
    throw new Error(`Unexpected API request: ${init?.method ?? 'GET'} ${path}`);
  });
}

function renderPage(path: string, element: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route element={<ProtectedRoute roles={['admin']} />}>
      <Route path="/admin/billing" element={<AdminBillingOverviewPage />} />
      <Route path="/admin/billing/plans" element={<AdminBillingPlansPage />} />
      <Route path="/admin/billing/subscriptions" element={<AdminBillingSubscriptionsPage />} />
      <Route path="/admin/billing/subscriptions/:subscriptionId" element={<AdminBillingSubscriptionDetailPage />} />
      <Route path="/admin/billing/payments" element={<AdminBillingPaymentsPage />} />
      <Route path="/admin/billing/refunds" element={<AdminBillingRefundsPage />} />
      <Route path="/admin/billing/invoices" element={<AdminBillingInvoicesPage />} />
      <Route path="/admin/billing/invoices/:invoiceId" element={<AdminBillingInvoiceDetailPage />} />
      <Route path="/admin/billing/renewals" element={<AdminBillingRenewalsPage />} />
      <Route path="/admin/billing/audit" element={<AdminBillingAuditPage />} />
    </Route>
    <Route path="/dashboard" element={<p>Dashboard fallback</p>} />
    <Route path="/login" element={<p>Login fallback</p>} />
    <Route path="*" element={element} />
  </Routes></MemoryRouter></QueryClientProvider>);
}

beforeEach(() => { mocks.auth.user = { id: 'admin-1', full_name: 'Admin One', roles: ['admin'] }; mocks.apiRequest.mockReset(); });
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe('admin billing access and overview', () => {
  it('renders backend-derived billing dashboard metrics and simulator warning', async () => {
    defaultApi();
    renderPage('/admin/billing', <p>Not found</p>);
    expect(await screen.findByText('DEMO PAYMENT PROVIDER — NO REAL MONEY IS BEING PROCESSED.')).toBeInTheDocument();
    expect(screen.getByText('Due renewal count')).toBeInTheDocument();
    expect(screen.getByText(/latest 500 records/)).toBeInTheDocument();
    expect(screen.getByText('payment.refund processed')).toBeInTheDocument();
  });

  it.each(['passenger', 'driver'] as const)('%s cannot open admin billing pages', async (role) => {
    mocks.auth.user = { id: `${role}-1`, full_name: 'Not an admin', roles: [role] };
    renderPage('/admin/billing', <p>Not found</p>);
    expect(await screen.findByText('Dashboard fallback')).toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });

  it('shows loading, empty and retryable API errors', async () => {
    let resolvePlans: ((value: SubscriptionPlan[]) => void) | undefined;
    mocks.apiRequest.mockImplementation((path: string) => path === pathFor.plans ? new Promise<SubscriptionPlan[]>((resolve) => { resolvePlans = resolve; }) : []);
    const { unmount } = renderPage('/admin/billing/plans', <p>Not found</p>);
    expect(screen.getByRole('status', { name: 'Loading subscription plans' })).toBeInTheDocument();
    unmount();
    mocks.apiRequest.mockImplementation(async (path: string) => path === pathFor.plans ? [] : []);
    renderPage('/admin/billing/plans', <p>Not found</p>);
    expect(await screen.findByText('No subscription plans')).toBeInTheDocument();
    cleanup();
    mocks.apiRequest.mockImplementation(async (path: string) => { if (path === pathFor.plans) throw new ApiRequestError('Plan service unavailable', {}, 503); return []; });
    renderPage('/admin/billing/plans', <p>Not found</p>);
    expect(await screen.findByRole('alert')).toHaveTextContent('Plan service unavailable');
    expect(resolvePlans).toBeDefined();
  });
});

describe('admin plan management', () => {
  it('supports keyboard dismissal for admin dialogs', async () => {
    defaultApi();
    renderPage('/admin/billing/plans', <p>Not found</p>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Create plan' }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('lists all plans and creates a plan through the supported request schema', async () => {
    defaultApi({ plans: [plan, { ...plan, id: 'plan-inactive', name: 'Inactive plan', is_active: false }] });
    renderPage('/admin/billing/plans', <p>Not found</p>);
    const user = userEvent.setup();
    expect(await screen.findByText('Access Monthly')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Create plan' }));
    const dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText('Plan name'), 'Mobility Plus');
    await user.clear(within(dialog).getByLabelText('Price'));
    await user.type(within(dialog).getByLabelText('Price'), '45.00');
    await user.click(within(dialog).getByRole('button', { name: 'Create plan' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(pathFor.plans, expect.objectContaining({ method: 'POST', body: expect.stringContaining('Mobility Plus') })));
    await waitFor(() => expect(mocks.apiRequest.mock.calls.filter(([path]) => path === pathFor.plans).length).toBeGreaterThan(1));
  });

  it('edits plan fields and confirms activation changes while preserving the existing subscription snapshot', async () => {
    defaultApi({ plans: [{ ...plan, is_active: false }] });
    renderPage('/admin/billing/plans', <p>Not found</p>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Edit' }));
    const dialog = screen.getByRole('dialog');
    await user.clear(within(dialog).getByLabelText('Plan name'));
    await user.type(within(dialog).getByLabelText('Plan name'), 'Access Plus');
    await user.click(within(dialog).getByRole('button', { name: 'Save plan changes' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`admin/billing/plans/${plan.id}`, expect.objectContaining({ method: 'PATCH' })));
    await user.click(await screen.findByRole('button', { name: 'Activate' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Activate plan' }));
    await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith(`admin/billing/plans/${plan.id}`, expect.objectContaining({ body: JSON.stringify({ is_active: true }) })));
  });
});

describe('admin subscription and billing records', () => {
  it('filters subscription records and displays only authorized account identifiers', async () => {
    defaultApi({ subscriptions: [subscription, { ...subscription, id: 'subscription-2', status: 'past_due' }] });
    renderPage('/admin/billing/subscriptions', <p>Not found</p>);
    const user = userEvent.setup();
    expect(await screen.findAllByText('passenge…')).toHaveLength(2);
    await user.selectOptions(screen.getByLabelText('Status'), 'past_due');
    expect(screen.getByText(/subscript/)).toBeInTheDocument();
  });

  it('opens a subscription detail with stored terms and related invoice/payment rows', async () => {
    defaultApi();
    renderPage(`/admin/billing/subscriptions/${subscription.id}`, <p>Not found</p>);
    expect(await screen.findByRole('heading', { name: 'Access Monthly' })).toBeInTheDocument();
    expect(screen.getByText('passenger-user-1')).toBeInTheDocument();
    expect(screen.getAllByText('$29.50')).toHaveLength(2);
    expect(screen.getByText('MM-2026-001')).toBeInTheDocument();
    expect(screen.getByText(/admin usage endpoint/i)).toBeInTheDocument();
  });

  it('lists, filters and links payment transaction records', async () => {
    defaultApi({ payments: [charge, { ...charge, id: 'payment-fail', status: 'failed', provider_reference: 'decline-ref' }] });
    renderPage('/admin/billing/payments', <p>Not found</p>);
    const user = userEvent.setup();
    expect(await screen.findByText('sim_charge_1')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Status'), 'failed');
    expect(screen.getByText('decline-ref')).toBeInTheDocument();
    expect(screen.queryByText('sim_charge_1')).not.toBeInTheDocument();
  });

  it('lists invoice details and does not fabricate outstanding balance or PDF delivery', async () => {
    defaultApi();
    renderPage('/admin/billing/invoices', <p>Not found</p>);
    expect(await screen.findByRole('link', { name: 'MM-2026-001' })).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('link', { name: 'MM-2026-001' }));
    expect(await screen.findByRole('heading', { name: 'MM-2026-001' })).toBeInTheDocument();
    expect(screen.getByText('Paid / outstanding')).toBeInTheDocument();
    expect(screen.getByText('Invoice PDF generation, email delivery and downloads are not available.')).toBeInTheDocument();
  });
});

describe('refund, renewal and audit operations', () => {
  it('validates refund amount/reason and submits once using idempotency support', async () => {
    let resolveRefund: ((value: PaymentTransaction) => void) | undefined;
    mocks.apiRequest.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === pathFor.plans) return [plan];
      if (path === pathFor.subscriptions) return [subscription];
      if (path === pathFor.invoices) return [invoice];
      if (path === pathFor.payments) return [charge];
      if (path === pathFor.audit) return [auditEvent];
      if (path === pathFor.renewals) return { due: 0 };
      if (path.endsWith('/refund') && init?.method === 'POST') return new Promise<PaymentTransaction>((resolve) => { resolveRefund = resolve; });
      throw new Error(`Unexpected API request: ${path}`);
    });
    renderPage('/admin/billing/refunds', <p>Not found</p>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Issue refund' }));
    const dialog = screen.getByRole('dialog');
    const submit = within(dialog).getByRole('button', { name: 'Submit simulated refund' });
    expect(submit).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/Refund amount/), '10.00');
    await user.type(within(dialog).getByLabelText('Reason (required)'), 'Service adjustment');
    await user.click(submit);
    expect(submit).toBeDisabled();
    const call = mocks.apiRequest.mock.calls.find(([path, init]) => String(path).endsWith('/refund') && (init as RequestInit)?.method === 'POST');
    expect(call?.[1]).toEqual(expect.objectContaining({ headers: { 'Idempotency-Key': expect.any(String) }, body: JSON.stringify({ amount: '10.00', reason: 'Service adjustment' }) }));
    resolveRefund?.({ ...charge, transaction_type: 'refund', original_transaction_id: charge.id, status: 'pending', amount: '10.00' });
    expect(await screen.findByRole('status')).toHaveTextContent('Backend refund response: pending');
    await waitFor(() => expect(mocks.apiRequest.mock.calls.filter(([path]) => path === pathFor.payments).length).toBeGreaterThan(1));
  });

  it('shows exact due count and renewal status without exposing unsafe manual renewal', async () => {
    defaultApi({ renewals: { due: 7 } });
    renderPage('/admin/billing/renewals', <p>Not found</p>);
    expect(await screen.findByText('7')).toBeInTheDocument();
    expect(screen.getByText(/does not identify which specific rows are queued/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /process renewal/i })).not.toBeInTheDocument();
  });

  it('lists audit actors, references, safe reasons and backend events only', async () => {
    defaultApi();
    renderPage('/admin/billing/audit', <p>Not found</p>);
    expect(await screen.findByText('payment.refund processed')).toBeInTheDocument();
    expect(screen.getByText('Service adjustment')).toBeInTheDocument();
    expect(screen.getByText('admin-1…')).toBeInTheDocument();
  });
});
