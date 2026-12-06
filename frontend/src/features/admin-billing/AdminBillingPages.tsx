import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, NavLink, useParams } from 'react-router-dom';
import { ApiRequestError } from '../../lib/api';
import {
  useAdminAuditEvents,
  useAdminInvoices,
  useAdminPayments,
  useAdminPlans,
  useAdminRefund,
  useAdminRenewalStatus,
  useAdminSubscriptions,
  useCreateAdminPlan,
  usePatchAdminPlan,
} from './api';
import type { BillingAuditEvent, Invoice, PaymentTransaction, PlanWrite, Subscription, SubscriptionPlan } from './types';
import './admin-billing.css';

function apiError(error: unknown): string {
  if (error instanceof ApiRequestError) {
    if (error.statusCode === 401) return 'Your session expired. Sign in again to continue.';
    if (error.statusCode === 403) return 'Your account is not authorized to access admin billing.';
    if (error.statusCode === 404) return error.message || 'The requested billing record was not found.';
    if (error.statusCode === 409 || error.statusCode === 422) return error.message || 'The billing service rejected these details.';
    return error.message || 'The billing service could not complete the request.';
  }
  return error instanceof Error ? error.message : 'The billing service could not complete the request.';
}

function ErrorState({ error, retry }: { error: unknown; retry: () => void }) {
  return <div className="admin-billing-error" role="alert"><p>{apiError(error)}</p><button className="button button-secondary" type="button" onClick={retry}>Retry</button></div>;
}

function LoadingState({ label = 'billing records' }: { label?: string }) {
  return <div className="admin-billing-loading" role="status" aria-label={`Loading ${label}`}><span /><span /><span /></div>;
}

function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="admin-billing-empty"><h2>{title}</h2>{children && <p>{children}</p>}</div>;
}

function dateTime(value: string | null | undefined): string {
  if (!value) return 'Not available';
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? 'Not available' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function dateOnly(value: string | null | undefined): string {
  if (!value) return 'Not available';
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? 'Not available' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date);
}

function money(value: string | number, currency: string): string {
  try { return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(value)); }
  catch { return `${currency} ${value}`; }
}

function label(value: string | null | undefined): string { return value ? value.replaceAll('_', ' ') : 'Not available'; }
function shortId(value: string | null | undefined): string { return value ? `${value.slice(0, 8)}…` : 'Not available'; }

function Status({ value }: { value: string }) {
  return <span className={`admin-billing-status status-${value.replaceAll('_', '-')}`}>{label(value)}</span>;
}

function PageTitle({ eyebrow, title, description, children }: { eyebrow: string; title: string; description: string; children?: ReactNode }) {
  return <header className="admin-billing-title"><p>{eyebrow}</p><div><div><h1>{title}</h1><span>{description}</span></div>{children}</div></header>;
}

function BillingNav() {
  const items = [
    ['/admin/billing', 'Overview', true], ['/admin/billing/plans', 'Plans', false],
    ['/admin/billing/subscriptions', 'Subscriptions', false], ['/admin/billing/payments', 'Payments', false],
    ['/admin/billing/refunds', 'Refunds', false], ['/admin/billing/invoices', 'Invoices', false],
    ['/admin/billing/renewals', 'Renewals', false], ['/admin/billing/audit', 'Audit log', false],
  ] as const;
  return <nav className="admin-billing-nav" aria-label="Billing administration">{items.map(([to, text, exact]) => <NavLink key={to} to={to} end={exact}>{text}</NavLink>)}</nav>;
}

function AdminBillingShell({ children }: { children: ReactNode }) {
  return <section className="admin-billing-page section-wrap"><PageTitle eyebrow="ADMINISTRATION · BILLING" title="Billing operations" description="Subscription plans, billing records and simulator operations." /><BillingNav />{children}</section>;
}

function useDialogA11y(open: boolean, onClose: () => void) {
  const ref = useRef<HTMLElement>(null);
  const closeRef = useRef(onClose);
  useEffect(() => { closeRef.current = onClose; }, [onClose]);
  useEffect(() => {
    if (!open) return;
    const dialog = ref.current;
    if (!dialog) return;
    const focusable = () => Array.from(dialog.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href]'));
    focusable()[0]?.focus();
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') { event.preventDefault(); closeRef.current(); return; }
      if (event.key !== 'Tab') return;
      const controls = focusable();
      if (!controls.length) return;
      const first = controls[0];
      const last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
    dialog.addEventListener('keydown', onKeyDown);
    return () => dialog.removeEventListener('keydown', onKeyDown);
  }, [open]);
  return ref;
}

function MetricCard({ label: title, value, detail }: { label: string; value: ReactNode; detail: string }) {
  return <article className="admin-billing-metric"><span>{title}</span><strong>{value}</strong><small>{detail}</small></article>;
}

function formatMinor(value: number, currency: string): string {
  return money((value / 100).toFixed(2), currency);
}

function toMinorUnits(value: string | number): number {
  const match = String(value).trim().match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) return 0;
  return Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'));
}

function currencyTotals(items: PaymentTransaction[], predicate: (payment: PaymentTransaction) => boolean): string {
  const totals = new Map<string, number>();
  for (const item of items) {
    if (!predicate(item)) continue;
    const cents = toMinorUnits(item.amount);
    if (Number.isFinite(cents)) totals.set(item.currency, (totals.get(item.currency) ?? 0) + cents);
  }
  return [...totals.entries()].map(([currency, cents]) => formatMinor(cents, currency)).join(' · ') || '—';
}

function visibleLimitNote() {
  return <p className="admin-billing-limit-note">The billing API returns at most the latest 500 records for each list. Counts and totals on this page describe only those returned records—not a complete ledger aggregate.</p>;
}

export function AdminBillingOverviewPage() {
  const plans = useAdminPlans();
  const subscriptions = useAdminSubscriptions();
  const payments = useAdminPayments();
  const invoices = useAdminInvoices();
  const renewals = useAdminRenewalStatus();
  const audit = useAdminAuditEvents();
  const errors = [plans, subscriptions, payments, invoices, renewals, audit].filter((query) => query.isError);
  if (errors.length) return <AdminBillingShell><ErrorState error={errors[0].error} retry={() => { void plans.refetch(); void subscriptions.refetch(); void payments.refetch(); void invoices.refetch(); void renewals.refetch(); void audit.refetch(); }} /></AdminBillingShell>;
  const loading = plans.isLoading || subscriptions.isLoading || payments.isLoading || invoices.isLoading || renewals.isLoading || audit.isLoading;
  if (loading) return <AdminBillingShell><LoadingState label="billing dashboard" /></AdminBillingShell>;
  const subRows = subscriptions.data ?? [];
  const paymentRows = payments.data ?? [];
  const chargeRows = paymentRows.filter((payment) => payment.transaction_type === 'charge');
  const paidCharges = chargeRows.filter((payment) => ['succeeded', 'partially_refunded', 'refunded'].includes(payment.status));
  const refunds = paymentRows.filter((payment) => payment.transaction_type === 'refund' && payment.status === 'succeeded');
  const failed = paymentRows.filter((payment) => payment.status === 'failed');
  const recentEvents = (audit.data ?? []).slice(0, 8);
  const upcoming = [...subRows].filter((subscription) => subscription.next_renewal_at && Date.parse(subscription.next_renewal_at) > Date.now()).sort((a, b) => (a.next_renewal_at ?? '').localeCompare(b.next_renewal_at ?? '')).slice(0, 6);
  return <AdminBillingShell>
    <aside className="admin-billing-demo" role="note"><strong>DEMO PAYMENT PROVIDER — NO REAL MONEY IS BEING PROCESSED.</strong><span>The configured provider is a simulator. Refund records are simulated and do not move money.</span></aside>
    {visibleLimitNote()}
    <div className="admin-billing-metrics">
      <MetricCard label="Active subscriptions" value={subRows.filter((item) => item.status === 'active').length} detail="Among latest subscription records" />
      <MetricCard label="Pending subscriptions" value={subRows.filter((item) => item.status === 'pending').length} detail="Among latest subscription records" />
      <MetricCard label="Cancelled subscriptions" value={subRows.filter((item) => item.status === 'cancelled').length} detail="Among latest subscription records" />
      <MetricCard label="Past-due / grace" value={subRows.filter((item) => ['past_due', 'grace_period'].includes(item.status)).length} detail="Among latest subscription records" />
      <MetricCard label="Due renewal count" value={renewals.data?.due ?? 'Unavailable'} detail="Exact count from renewal endpoint" />
      <MetricCard label="Successful charge amount" value={currencyTotals(paidCharges, (item) => item.transaction_type === 'charge' && ['succeeded', 'partially_refunded', 'refunded'].includes(item.status))} detail={`${paidCharges.length} successful charge records; original charge amounts`} />
      <MetricCard label="Failed payment transactions" value={failed.length} detail="Charges and refunds in returned records" />
      <MetricCard label="Successful refunds" value={currencyTotals(refunds, (item) => item.transaction_type === 'refund' && item.status === 'succeeded')} detail={`${refunds.length} successful simulated refunds`} />
      <MetricCard label="Invoices listed" value={(invoices.data ?? []).length} detail="Among latest invoice records" />
      <MetricCard label="Active plans" value={(plans.data ?? []).filter((item) => item.is_active).length} detail="Among returned plans" />
    </div>
    <div className="admin-billing-overview-grid">
      <section className="admin-billing-panel"><div className="admin-billing-panel-heading"><div><p>RENEWAL DATES</p><h2>Upcoming dates</h2></div><Link to="/admin/billing/renewals">View renewals</Link></div>
        {upcoming.length ? <ul className="admin-billing-renewal-list">{upcoming.map((subscription) => <li key={subscription.id}><div><strong>{shortId(subscription.id)}</strong><span>Account {shortId(subscription.user_id)} · {label(subscription.status)}</span></div><time>{dateTime(subscription.next_renewal_at)}</time></li>)}</ul> : <EmptyState title="No renewal dates returned">Subscription records without a next renewal date are omitted from this summary.</EmptyState>}
      </section>
      <section className="admin-billing-panel"><div className="admin-billing-panel-heading"><div><p>AUDIT EVENTS</p><h2>Recent billing activity</h2></div><Link to="/admin/billing/audit">View audit log</Link></div>
        {recentEvents.length ? <ul className="admin-billing-event-list">{recentEvents.map((event) => <li key={event.id}><div><strong>{label(event.event_type)}</strong><span>{event.subscription_id ? `Subscription ${shortId(event.subscription_id)}` : event.invoice_id ? `Invoice ${shortId(event.invoice_id)}` : event.transaction_id ? `Transaction ${shortId(event.transaction_id)}` : 'Billing event'}</span></div><time>{dateTime(event.created_at)}</time></li>)}</ul> : <EmptyState title="No billing audit activity">No audit events are currently returned.</EmptyState>}
      </section>
    </div>
  </AdminBillingShell>;
}

const emptyDraft = (): PlanWrite => ({ name: '', description: '', price: '0.00', currency: 'USD', billing_cycle: 'monthly', billing_cycle_count: 1, ride_allowance: null, is_family_plan: false, max_dependents: 0, shared_ride_allowance: true, benefits: [], is_active: true });

function draftFrom(plan: SubscriptionPlan): PlanWrite {
  return { name: plan.name, description: plan.description, price: plan.price, currency: plan.currency, billing_cycle: plan.billing_cycle, billing_cycle_count: plan.billing_cycle_count, ride_allowance: plan.ride_allowance, is_family_plan: plan.is_family_plan, max_dependents: plan.max_dependents, shared_ride_allowance: plan.shared_ride_allowance, benefits: [...plan.benefits], is_active: plan.is_active };
}

function PlanEditor({ plan, onClose, onSaved }: { plan: SubscriptionPlan | null; onClose: () => void; onSaved: (message: string) => void }) {
  const create = useCreateAdminPlan();
  const update = usePatchAdminPlan();
  const [draft, setDraft] = useState<PlanWrite>(() => plan ? draftFrom(plan) : emptyDraft());
  const [benefitText, setBenefitText] = useState(() => draft.benefits.join('\n'));
  const [error, setError] = useState<unknown>(null);
  const pending = create.isPending || update.isPending;
  const dialogRef = useDialogA11y(true, () => { if (!pending) onClose(); });
  function field<K extends keyof PlanWrite>(key: K, value: PlanWrite[K]) { setDraft((current) => ({ ...current, [key]: value })); }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const benefits = benefitText.split('\n').map((item) => item.trim()).filter(Boolean);
    if (draft.is_family_plan && draft.max_dependents < 1) { setError(new Error('A family plan must allow at least one dependent.')); return; }
    if (plan && plan.ride_allowance !== null && draft.ride_allowance === null) { setError(new Error('The current backend plan-patch service cannot clear a ride allowance to unlimited. Keep the existing limit or create a separate plan.')); return; }
    if (new Set(benefits).size !== benefits.length || benefits.some((item) => item.length > 160)) { setError(new Error('Benefits must be unique and no longer than 160 characters each.')); return; }
    const values = { ...draft, benefits, currency: draft.currency.toUpperCase(), description: plan ? (draft.description?.trim() ?? '') : (draft.description?.trim() || null) };
    setError(null);
    try {
      if (plan) await update.mutateAsync({ id: plan.id, values });
      else await create.mutateAsync(values);
      onSaved(plan ? 'Plan changes saved. Existing subscriptions retain their stored terms.' : 'Plan created and returned by the billing service.');
      onClose();
    } catch (cause) { setError(cause); }
  }

  return <div className="admin-billing-dialog-backdrop"><section ref={dialogRef} className="admin-billing-dialog" role="dialog" aria-modal="true" aria-labelledby="plan-editor-title"><h2 id="plan-editor-title">{plan ? 'Edit plan' : 'Create plan'}</h2><p>Plan changes affect new subscriptions only; existing subscriptions retain their stored price and benefit snapshots.</p>
    {error !== null && <p className="admin-billing-inline-error" role="alert">{apiError(error)}</p>}
    <form className="admin-billing-form" onSubmit={(event) => void submit(event)}>
      <label>Plan name<input required minLength={2} maxLength={120} value={draft.name} onChange={(event) => field('name', event.target.value)} /></label>
      <label>Description<textarea maxLength={500} value={draft.description ?? ''} onChange={(event) => field('description', event.target.value)} /></label>
      <div className="admin-billing-form-row"><label>Price<input type="number" min="0" step="0.01" max="9999999999.99" required value={draft.price} onChange={(event) => field('price', event.target.value)} /></label><label>Currency<input minLength={3} maxLength={3} pattern="[A-Za-z]{3}" required value={draft.currency} onChange={(event) => field('currency', event.target.value.toUpperCase())} /></label></div>
      <div className="admin-billing-form-row"><label>Billing interval<select value={draft.billing_cycle} onChange={(event) => field('billing_cycle', event.target.value as PlanWrite['billing_cycle'])}><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="yearly">Yearly</option></select></label><label>Interval count<input type="number" min="1" max="52" step="1" required value={draft.billing_cycle_count} onChange={(event) => field('billing_cycle_count', Number(event.target.value))} /></label></div>
      <label>Ride allowance<input type="number" min="0" step="1" placeholder="Leave blank for unlimited" value={draft.ride_allowance ?? ''} onChange={(event) => field('ride_allowance', event.target.value === '' ? null : Number(event.target.value))} /></label>
      <label className="admin-billing-checkbox"><input type="checkbox" checked={draft.is_family_plan} onChange={(event) => field('is_family_plan', event.target.checked)} /> Family plan</label>
      <div className="admin-billing-form-row"><label>Maximum dependents<input type="number" min="0" max="100" step="1" value={draft.max_dependents} onChange={(event) => field('max_dependents', Number(event.target.value))} /></label><label className="admin-billing-checkbox"><input type="checkbox" checked={draft.shared_ride_allowance} onChange={(event) => field('shared_ride_allowance', event.target.checked)} /> Shared ride allowance</label></div>
      <label>Benefits (one per line)<textarea value={benefitText} onChange={(event) => setBenefitText(event.target.value)} /></label>
      <label className="admin-billing-checkbox"><input type="checkbox" checked={draft.is_active} onChange={(event) => field('is_active', event.target.checked)} /> Available for new subscriptions</label>
      <div className="admin-billing-dialog-actions"><button className="button button-secondary" type="button" onClick={onClose} disabled={pending}>Cancel</button><button className="button button-primary" type="submit" disabled={pending}>{pending ? 'Saving…' : plan ? 'Save plan changes' : 'Create plan'}</button></div>
    </form>
  </section></div>;
}

function ConfirmDialog({ title, description, confirmText, onCancel, onConfirm, busy }: { title: string; description: string; confirmText: string; onCancel: () => void; onConfirm: () => void; busy: boolean }) {
  const dialogRef = useDialogA11y(true, () => { if (!busy) onCancel(); });
  return <div className="admin-billing-dialog-backdrop"><section ref={dialogRef} className="admin-billing-dialog compact-dialog" role="dialog" aria-modal="true" aria-labelledby="billing-confirm-title"><h2 id="billing-confirm-title">{title}</h2><p>{description}</p><div className="admin-billing-dialog-actions"><button className="button button-secondary" type="button" onClick={onCancel} disabled={busy}>Cancel</button><button className="button button-danger" type="button" onClick={onConfirm} disabled={busy}>{busy ? 'Saving…' : confirmText}</button></div></section></div>;
}

export function AdminBillingPlansPage() {
  const query = useAdminPlans();
  const patch = usePatchAdminPlan();
  const [editing, setEditing] = useState<SubscriptionPlan | null | undefined>(undefined);
  const [toggleTarget, setToggleTarget] = useState<SubscriptionPlan | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [feedback, setFeedback] = useState('');
  async function togglePlan() {
    if (!toggleTarget) return;
    setError(null);
    try { await patch.mutateAsync({ id: toggleTarget.id, values: { is_active: !toggleTarget.is_active } }); setFeedback(`Plan ${toggleTarget.is_active ? 'deactivated' : 'activated'} for new subscriptions.`); setToggleTarget(null); }
    catch (cause) { setError(cause); }
  }
  return <AdminBillingShell><div className="admin-billing-page-tools"><p>Manage plan definitions. Existing subscriptions retain their original snapshots.</p><button className="button button-primary" type="button" onClick={() => setEditing(null)}>Create plan</button></div>
    {feedback && <p className="admin-billing-feedback" role="status">{feedback}</p>}{error !== null && <p className="admin-billing-inline-error" role="alert">{apiError(error)}</p>}
    {query.isLoading ? <LoadingState label="subscription plans" /> : query.isError ? <ErrorState error={query.error} retry={() => void query.refetch()} /> : query.data?.length ? <div className="admin-billing-table-wrap"><table className="admin-billing-table"><caption>Subscription plans</caption><thead><tr><th>Name</th><th>Price</th><th>Allowance</th><th>Family</th><th>Version</th><th>Status</th><th>Actions</th></tr></thead><tbody>{query.data.map((plan) => <tr key={plan.id}><th scope="row">{plan.name}<small>{plan.description}</small></th><td>{money(plan.price, plan.currency)} / {plan.billing_cycle_count} {plan.billing_cycle}</td><td>{plan.ride_allowance ?? 'Unlimited'}</td><td>{plan.is_family_plan ? `Yes · ${plan.max_dependents} dependents` : 'No'}</td><td>{plan.version}</td><td><Status value={plan.is_active ? 'active' : 'inactive'} /></td><td><div className="admin-billing-row-actions"><button className="button button-secondary" type="button" onClick={() => setEditing(plan)}>Edit</button><button className="button button-secondary" type="button" disabled={patch.isPending} onClick={() => setToggleTarget(plan)}>{plan.is_active ? 'Deactivate' : 'Activate'}</button></div></td></tr>)}</tbody></table></div> : <EmptyState title="No subscription plans">Create the first plan to make it available for configuration.</EmptyState>}
    {editing !== undefined && <PlanEditor plan={editing} onClose={() => setEditing(undefined)} onSaved={setFeedback} />}
    {toggleTarget && <ConfirmDialog title={`${toggleTarget.is_active ? 'Deactivate' : 'Activate'} this plan?`} description={toggleTarget.is_active ? 'New customers will no longer be able to purchase this plan. Existing subscription price snapshots remain unchanged.' : 'This plan will become available for new subscriptions.'} confirmText={toggleTarget.is_active ? 'Deactivate plan' : 'Activate plan'} onCancel={() => setToggleTarget(null)} onConfirm={() => void togglePlan()} busy={patch.isPending} />}
  </AdminBillingShell>;
}

function SubscriptionTable({ rows }: { rows: Subscription[] }) {
  const plans = useAdminPlans();
  const planNames = new Map((plans.data ?? []).map((plan) => [plan.id, plan.name]));
  return <div className="admin-billing-table-wrap"><table className="admin-billing-table"><caption>Subscription records (latest 500)</caption><thead><tr><th>Subscription</th><th>Account ID</th><th>Plan</th><th>Price snapshot</th><th>Renewal</th><th>Status</th></tr></thead><tbody>{rows.map((item) => <tr key={item.id}><th scope="row"><Link to={`/admin/billing/subscriptions/${item.id}`}>{shortId(item.id)}</Link></th><td>{shortId(item.user_id)}</td><td>{planNames.get(item.plan_id) ?? shortId(item.plan_id)}</td><td>{money(item.price_snapshot, item.currency_snapshot)}</td><td>{dateTime(item.next_renewal_at)}</td><td><Status value={item.status} /></td></tr>)}</tbody></table></div>;
}

export function AdminBillingSubscriptionsPage() {
  const query = useAdminSubscriptions();
  const plans = useAdminPlans();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [planFilter, setPlanFilter] = useState('all');
  const rows = useMemo(() => (query.data ?? []).filter((item) => (statusFilter === 'all' || item.status === statusFilter) && (planFilter === 'all' || item.plan_id === planFilter) && `${item.id} ${item.user_id} ${item.plan_id}`.toLowerCase().includes(search.toLowerCase())), [query.data, statusFilter, planFilter, search]);
  return <AdminBillingShell><div className="admin-billing-filters"><label>Search subscription/account/plan<input value={search} onChange={(event) => setSearch(event.target.value)} /></label><label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All statuses</option>{['pending', 'trialing', 'active', 'past_due', 'grace_period', 'paused', 'cancelled', 'expired'].map((status) => <option key={status} value={status}>{label(status)}</option>)}</select></label><label>Plan<select value={planFilter} onChange={(event) => setPlanFilter(event.target.value)}><option value="all">All plans</option>{(plans.data ?? []).map((plan) => <option key={plan.id} value={plan.id}>{plan.name}</option>)}</select></label></div>
    {query.isLoading ? <LoadingState label="subscriptions" /> : query.isError ? <ErrorState error={query.error} retry={() => void query.refetch()} /> : rows.length ? <SubscriptionTable rows={rows} /> : <EmptyState title="No matching subscriptions">Change the search or filters, or retry after new records are available.</EmptyState>}{visibleLimitNote()}</AdminBillingShell>;
}

function DataFact({ title, children }: { title: string; children: ReactNode }) { return <div className="admin-billing-fact"><dt>{title}</dt><dd>{children}</dd></div>; }

export function AdminBillingSubscriptionDetailPage() {
  const { subscriptionId = '' } = useParams();
  const subscriptions = useAdminSubscriptions();
  const plans = useAdminPlans();
  const invoices = useAdminInvoices();
  const payments = useAdminPayments();
  const subscription = subscriptions.data?.find((item) => item.id === subscriptionId);
  const plan = plans.data?.find((item) => item.id === subscription?.plan_id);
  const relatedInvoices = (invoices.data ?? []).filter((item) => item.subscription_id === subscriptionId);
  const invoiceIds = new Set(relatedInvoices.map((item) => item.id));
  const relatedPayments = (payments.data ?? []).filter((item) => invoiceIds.has(item.invoice_id));
  const errorQuery = [subscriptions, plans, invoices, payments].find((query) => query.isError);
  if (errorQuery?.isError) return <AdminBillingShell><ErrorState error={errorQuery.error} retry={() => { void subscriptions.refetch(); void plans.refetch(); void invoices.refetch(); void payments.refetch(); }} /></AdminBillingShell>;
  if ([subscriptions, plans, invoices, payments].some((query) => query.isLoading)) return <AdminBillingShell><LoadingState label="subscription detail" /></AdminBillingShell>;
  if (!subscription) return <AdminBillingShell><EmptyState title="Subscription not found in returned records">The admin list is capped at 500 subscriptions. This detail page searches that list because no separate admin detail endpoint is available.</EmptyState><Link className="text-link" to="/admin/billing/subscriptions">Back to subscriptions</Link></AdminBillingShell>;
  return <AdminBillingShell><Link className="admin-billing-back" to="/admin/billing/subscriptions">← All subscriptions</Link><div className="admin-billing-detail-heading"><div><p>SUBSCRIPTION DETAIL</p><h2>{plan?.name ?? shortId(subscription.plan_id)}</h2><span>{subscription.id}</span></div><Status value={subscription.status} /></div>
    <section className="admin-billing-panel"><h2>Subscription snapshot</h2><dl className="admin-billing-facts"><DataFact title="Account ID">{subscription.user_id}</DataFact><DataFact title="Plan ID">{subscription.plan_id}</DataFact><DataFact title="Pending plan">{subscription.pending_plan_id ?? 'None'}</DataFact><DataFact title="Price snapshot">{money(subscription.price_snapshot, subscription.currency_snapshot)} · {subscription.billing_cycle_count_snapshot} {subscription.billing_cycle_snapshot}</DataFact><DataFact title="Ride allowance">{subscription.ride_allowance_snapshot ?? 'Unlimited'}</DataFact><DataFact title="Family snapshot">{subscription.family_enabled_snapshot ? `Enabled · up to ${subscription.max_dependents_snapshot} dependents` : 'Not included'}</DataFact><DataFact title="Started">{dateTime(subscription.started_at)}</DataFact><DataFact title="Current period">{dateOnly(subscription.current_period_start)} – {dateOnly(subscription.current_period_end)}</DataFact><DataFact title="Next renewal">{dateTime(subscription.next_renewal_at)}</DataFact><DataFact title="Cancel at period end">{subscription.cancel_at_period_end ? 'Yes' : 'No'}</DataFact><DataFact title="Retry count">{subscription.retry_count}</DataFact><DataFact title="Grace until">{dateTime(subscription.grace_until)}</DataFact></dl>
      <p className="admin-billing-limit-note">The admin API provides account IDs but no customer name/contact or admin usage endpoint. Member-level family usage is not exposed.</p><p>No administrative subscription state transition endpoint is available; changes must use supported customer service operations.</p></section>
    <section className="admin-billing-panel"><h2>Invoices</h2>{relatedInvoices.length ? <InvoiceTable rows={relatedInvoices} /> : <EmptyState title="No invoices returned for this subscription" />}</section>
    <section className="admin-billing-panel"><h2>Payment transactions</h2>{relatedPayments.length ? <PaymentTable rows={relatedPayments} /> : <EmptyState title="No payment transactions returned for this subscription" />}</section>
  </AdminBillingShell>;
}

function InvoiceTable({ rows }: { rows: Invoice[] }) {
  return <div className="admin-billing-table-wrap"><table className="admin-billing-table"><caption>Invoice records</caption><thead><tr><th>Invoice</th><th>Subscription</th><th>Issued</th><th>Due</th><th>Total</th><th>Status</th></tr></thead><tbody>{rows.map((item) => <tr key={item.id}><th scope="row"><Link to={`/admin/billing/invoices/${item.id}`}>{item.invoice_number}</Link></th><td><Link to={`/admin/billing/subscriptions/${item.subscription_id}`}>{shortId(item.subscription_id)}</Link></td><td>{dateOnly(item.issued_at)}</td><td>{dateOnly(item.due_at)}</td><td>{money(item.total_amount, item.currency)}</td><td><Status value={item.status} /></td></tr>)}</tbody></table></div>;
}

export function AdminBillingInvoicesPage() {
  const query = useAdminInvoices();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const rows = useMemo(() => (query.data ?? []).filter((item) => (statusFilter === 'all' || item.status === statusFilter) && `${item.invoice_number} ${item.id} ${item.subscription_id}`.toLowerCase().includes(search.toLowerCase())), [query.data, statusFilter, search]);
  return <AdminBillingShell><div className="admin-billing-filters"><label>Search invoice/subscription<input value={search} onChange={(event) => setSearch(event.target.value)} /></label><label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All statuses</option>{['draft', 'open', 'paid', 'past_due', 'void', 'uncollectible', 'failed', 'refunded'].map((status) => <option key={status} value={status}>{label(status)}</option>)}</select></label></div>{query.isLoading ? <LoadingState label="invoices" /> : query.isError ? <ErrorState error={query.error} retry={() => void query.refetch()} /> : rows.length ? <InvoiceTable rows={rows} /> : <EmptyState title="No matching invoices">Invoices returned by the billing service will appear here.</EmptyState>}{visibleLimitNote()}</AdminBillingShell>;
}

export function AdminBillingInvoiceDetailPage() {
  const { invoiceId = '' } = useParams();
  const invoices = useAdminInvoices();
  const subscriptions = useAdminSubscriptions();
  const payments = useAdminPayments();
  const invoice = invoices.data?.find((item) => item.id === invoiceId);
  const relatedPayments = (payments.data ?? []).filter((item) => item.invoice_id === invoiceId);
  const subscription = subscriptions.data?.find((item) => item.id === invoice?.subscription_id);
  const errorQuery = [invoices, subscriptions, payments].find((query) => query.isError);
  if (errorQuery?.isError) return <AdminBillingShell><ErrorState error={errorQuery.error} retry={() => { void invoices.refetch(); void subscriptions.refetch(); void payments.refetch(); }} /></AdminBillingShell>;
  if ([invoices, subscriptions, payments].some((query) => query.isLoading)) return <AdminBillingShell><LoadingState label="invoice detail" /></AdminBillingShell>;
  if (!invoice) return <AdminBillingShell><EmptyState title="Invoice not found in returned records">The invoice list is capped at 500 rows, and there is no separate admin invoice-detail endpoint.</EmptyState><Link className="text-link" to="/admin/billing/invoices">Back to invoices</Link></AdminBillingShell>;
  return <AdminBillingShell><Link className="admin-billing-back" to="/admin/billing/invoices">← All invoices</Link><div className="admin-billing-detail-heading"><div><p>INVOICE DETAIL</p><h2>{invoice.invoice_number}</h2><span>{invoice.id}</span></div><Status value={invoice.status} /></div>
    <section className="admin-billing-panel"><h2>Invoice amounts and terms</h2><dl className="admin-billing-facts"><DataFact title="Subscription">{subscription ? <Link to={`/admin/billing/subscriptions/${subscription.id}`}>{shortId(subscription.id)}</Link> : shortId(invoice.subscription_id)}</DataFact><DataFact title="Issue date">{dateTime(invoice.issued_at)}</DataFact><DataFact title="Due date">{dateTime(invoice.due_at)}</DataFact><DataFact title="Billing period">{dateOnly(invoice.period_start)} – {dateOnly(invoice.period_end)}</DataFact><DataFact title="Currency">{invoice.currency}</DataFact><DataFact title="Subtotal">{money(invoice.subtotal, invoice.currency)}</DataFact><DataFact title="Tax">{money(invoice.tax_amount, invoice.currency)}{invoice.tax_details.configured === false ? ' · not configured' : ''}</DataFact><DataFact title="Total">{money(invoice.total_amount, invoice.currency)}</DataFact><DataFact title="Paid / outstanding">Not provided by the admin invoice response</DataFact><DataFact title="Paid at">{dateTime(invoice.paid_at)}</DataFact></dl>
      <h3>Line items</h3>{invoice.line_items.length ? <ul className="admin-billing-line-items">{invoice.line_items.map((item, index) => <li key={`${String(item.description ?? 'item')}-${index}`}><span>{String(item.description ?? 'Line item')} · qty {String(item.quantity ?? '—')}</span><strong>{money(String(item.amount ?? '0'), invoice.currency)}</strong></li>)}</ul> : <EmptyState title="No line-item details returned" />}
      <p className="admin-billing-limit-note">Invoice PDF generation, email delivery and downloads are not available.</p></section>
    <section className="admin-billing-panel"><h2>Transactions</h2>{relatedPayments.length ? <PaymentTable rows={relatedPayments} /> : <EmptyState title="No transactions returned for this invoice" />}</section>
  </AdminBillingShell>;
}

function subscriptionForInvoice(invoiceId: string, invoices: Invoice[], subscriptions: Subscription[]) {
  const invoice = invoices.find((item) => item.id === invoiceId);
  return invoice ? subscriptions.find((item) => item.id === invoice.subscription_id) : undefined;
}

function PaymentTable({ rows, invoices = [] }: { rows: PaymentTransaction[]; invoices?: Invoice[] }) {
  const ids = new Map(invoices.map((invoice) => [invoice.id, invoice.subscription_id]));
  return <div className="admin-billing-table-wrap"><table className="admin-billing-table"><caption>Payment transactions</caption><thead><tr><th>Transaction</th><th>Type</th><th>Invoice / subscription</th><th>Provider reference</th><th>Amount</th><th>Provider</th><th>Date</th><th>Status</th></tr></thead><tbody>{rows.map((item) => <tr key={item.id}><th scope="row">{shortId(item.id)}</th><td>{label(item.transaction_type)}</td><td><Link to={`/admin/billing/invoices/${item.invoice_id}`}>{shortId(item.invoice_id)}</Link>{ids.has(item.invoice_id) && <><br /><Link to={`/admin/billing/subscriptions/${ids.get(item.invoice_id)}`}>{shortId(ids.get(item.invoice_id))}</Link></>}</td><td>{item.provider_reference ?? 'Not supplied'}</td><td>{money(item.amount, item.currency)}</td><td>{item.provider}{item.is_simulated ? ' · simulated' : ''}</td><td>{dateTime(item.processed_at ?? item.created_at)}</td><td><Status value={item.status} /></td></tr>)}</tbody></table></div>;
}

export function AdminBillingPaymentsPage() {
  const query = useAdminPayments();
  const invoices = useAdminInvoices();
  const subscriptions = useAdminSubscriptions();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const rows = useMemo(() => (query.data ?? []).filter((item) => (statusFilter === 'all' || item.status === statusFilter) && `${item.id} ${item.invoice_id} ${subscriptionForInvoice(item.invoice_id, invoices.data ?? [], subscriptions.data ?? [])?.id ?? ''} ${item.provider_reference ?? ''}`.toLowerCase().includes(search.toLowerCase())), [query.data, statusFilter, search, invoices.data, subscriptions.data]);
  return <AdminBillingShell><aside className="admin-billing-demo" role="note"><strong>DEMO PAYMENT PROVIDER — NO REAL MONEY IS BEING PROCESSED.</strong><span>Payment rows are simulator records, not evidence of gateway settlement.</span></aside><div className="admin-billing-filters"><label>Search payment/invoice/subscription/reference<input value={search} onChange={(event) => setSearch(event.target.value)} /></label><label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All statuses</option>{['pending', 'succeeded', 'failed', 'cancelled', 'partially_refunded', 'refunded'].map((status) => <option key={status} value={status}>{label(status)}</option>)}</select></label></div>{query.isLoading || invoices.isLoading || subscriptions.isLoading ? <LoadingState label="payments" /> : query.isError || invoices.isError || subscriptions.isError ? <ErrorState error={query.error ?? invoices.error ?? subscriptions.error} retry={() => { void query.refetch(); void invoices.refetch(); void subscriptions.refetch(); }} /> : rows.length ? <PaymentTable rows={rows} invoices={invoices.data ?? []} /> : <EmptyState title="No matching payment transactions">Payment attempts and refunds returned by the backend will appear here.</EmptyState>}{visibleLimitNote()}</AdminBillingShell>;
}

function refundableAmount(transaction: PaymentTransaction, all: PaymentTransaction[]): string {
  const refunded = all.filter((item) => item.original_transaction_id === transaction.id && item.transaction_type === 'refund' && item.status === 'succeeded').reduce((sum, item) => sum + toMinorUnits(item.amount), 0);
  return Math.max(0, toMinorUnits(transaction.amount) - refunded).toFixed(0);
}

function decimalFromMinor(minor: string): string { return (Number(minor) / 100).toFixed(2); }
function newIdempotencyKey(): string { return globalThis.crypto?.randomUUID?.() ?? `refund-${Date.now()}-${Math.random().toString(36).slice(2)}`; }

export function AdminBillingRefundsPage() {
  const payments = useAdminPayments();
  const invoices = useAdminInvoices();
  const subscriptions = useAdminSubscriptions();
  const refund = useAdminRefund();
  const [selected, setSelected] = useState<PaymentTransaction | null>(null);
  const [amount, setAmount] = useState('');
  const [reason, setReason] = useState('');
  const [idempotencyKey, setIdempotencyKey] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [feedback, setFeedback] = useState('');
  const dialogRef = useDialogA11y(Boolean(selected), () => { if (!refund.isPending) setSelected(null); });
  const pendingRefunds = new Set((payments.data ?? []).filter((item) => item.transaction_type === 'refund' && item.status === 'pending' && item.original_transaction_id).map((item) => item.original_transaction_id));
  const rows = (payments.data ?? []).filter((item) => item.transaction_type === 'charge' && ['succeeded', 'partially_refunded'].includes(item.status) && !pendingRefunds.has(item.id));
  const remaining = selected ? decimalFromMinor(refundableAmount(selected, payments.data ?? [])) : '0.00';
  const amountMinor = toMinorUnits(amount);
  const remainingMinor = toMinorUnits(remaining);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || amountMinor <= 0 || amountMinor > remainingMinor || reason.trim().length < 3) return;
    setError(null); setFeedback('');
    try {
      const response = await refund.mutateAsync({ transactionId: selected.id, amount: decimalFromMinor(String(amountMinor)), reason: reason.trim(), idempotencyKey });
      setFeedback(`Backend refund response: ${label(response.status)} · ${money(response.amount, response.currency)} · ${response.provider}.`);
      setSelected(null); setAmount(''); setReason(''); setIdempotencyKey('');
    } catch (cause) { setError(cause); }
  }
  return <AdminBillingShell><aside className="admin-billing-demo" role="note"><strong>DEMO PAYMENT PROVIDER — NO REAL MONEY IS BEING PROCESSED.</strong><span>This refund request is sent to the configured simulator and does not move real funds.</span></aside>
    {feedback && <p className="admin-billing-feedback" role="status">{feedback}</p>}{error !== null && <p className="admin-billing-inline-error" role="alert">{apiError(error)}</p>}
    {payments.isLoading || invoices.isLoading || subscriptions.isLoading ? <LoadingState label="eligible refund transactions" /> : payments.isError || invoices.isError || subscriptions.isError ? <ErrorState error={payments.error ?? invoices.error ?? subscriptions.error} retry={() => { void payments.refetch(); void invoices.refetch(); void subscriptions.refetch(); }} /> : rows.length ? <>
      <p className="admin-billing-limit-note">The backend revalidates the remaining refundable amount and status under transaction locks. This screen's balance is only a convenience based on returned records; the server is authoritative.</p>
      <div className="admin-billing-table-wrap"><table className="admin-billing-table"><caption>Eligible charge records</caption><thead><tr><th>Charge</th><th>Invoice</th><th>Subscription</th><th>Original amount</th><th>Remaining (estimated)</th><th>Status</th><th>Action</th></tr></thead><tbody>{rows.map((item) => { const invoiceId = (invoices.data ?? []).find((invoice) => invoice.id === item.invoice_id)?.subscription_id; return <tr key={item.id}><th scope="row">{shortId(item.id)}</th><td>{shortId(item.invoice_id)}</td><td>{shortId(invoiceId)}</td><td>{money(item.amount, item.currency)}</td><td>{money(decimalFromMinor(refundableAmount(item, payments.data ?? [])), item.currency)}</td><td><Status value={item.status} /></td><td><button className="button button-secondary" type="button" disabled={Number(refundableAmount(item, payments.data ?? [])) <= 0 || refund.isPending} onClick={() => { setSelected(item); setAmount(''); setReason(''); setError(null); setIdempotencyKey(newIdempotencyKey()); }}>Issue refund</button></td></tr>; })}</tbody></table></div>
    </> : <EmptyState title="No refundable charges in returned transactions">Only successful or partially refunded charge transactions are listed. Failed, pending and refund records cannot be selected.</EmptyState>}
    {selected && <div className="admin-billing-dialog-backdrop"><section ref={dialogRef} className="admin-billing-dialog" role="dialog" aria-modal="true" aria-labelledby="refund-title"><h2 id="refund-title">Confirm simulated refund</h2><p>Charge {selected.id} · refundable balance shown from current records: {money(remaining, selected.currency)}.</p><form className="admin-billing-form" onSubmit={(event) => void submit(event)}>{error !== null && <p role="alert" className="admin-billing-inline-error">{apiError(error)}</p>}<label>Refund amount ({selected.currency})<input type="number" required min="0.01" max={remaining} step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label><label>Reason (required)<textarea required minLength={3} maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /></label><div className="admin-billing-dialog-actions"><button className="button button-secondary" type="button" disabled={refund.isPending} onClick={() => setSelected(null)}>Cancel</button><button className="button button-danger" type="submit" disabled={refund.isPending || !amount || amountMinor <= 0 || amountMinor > remainingMinor || reason.trim().length < 3}>{refund.isPending ? 'Submitting…' : 'Submit simulated refund'}</button></div></form></section></div>}
  </AdminBillingShell>;
}

export function AdminBillingRenewalsPage() {
  const renewal = useAdminRenewalStatus();
  const subscriptions = useAdminSubscriptions();
  const rows = [...(subscriptions.data ?? [])].filter((item) => item.next_renewal_at).sort((a, b) => (a.next_renewal_at ?? '').localeCompare(b.next_renewal_at ?? ''));
  return <AdminBillingShell><div className="admin-billing-renewal-callout"><span>Due renewal count returned by backend</span><strong>{renewal.data?.due ?? (renewal.isLoading ? '…' : 'Unavailable')}</strong></div><p className="admin-billing-limit-note">The renewal endpoint exposes a due count only. This list shows timestamps from the latest 500 subscription records; the API does not identify which specific rows are queued for processing. Celery renewal processing remains the supported workflow.</p>
    {renewal.isError && <ErrorState error={renewal.error} retry={() => void renewal.refetch()} />}{subscriptions.isLoading ? <LoadingState label="renewal dates" /> : subscriptions.isError ? <ErrorState error={subscriptions.error} retry={() => void subscriptions.refetch()} /> : rows.length ? <SubscriptionTable rows={rows} /> : <EmptyState title="No renewal timestamps returned" />}
  </AdminBillingShell>;
}

function safeAuditReason(event: BillingAuditEvent): string | null {
  const reason = event.details.reason;
  return typeof reason === 'string' ? reason : null;
}

export function AdminBillingAuditPage() {
  const query = useAdminAuditEvents();
  const [search, setSearch] = useState('');
  const rows = useMemo(() => (query.data ?? []).filter((event) => `${event.event_type} ${event.subscription_id ?? ''} ${event.invoice_id ?? ''} ${event.transaction_id ?? ''} ${safeAuditReason(event) ?? ''}`.toLowerCase().includes(search.toLowerCase())), [query.data, search]);
  return <AdminBillingShell><div className="admin-billing-filters"><label>Search events and record IDs<input value={search} onChange={(event) => setSearch(event.target.value)} /></label></div>{query.isLoading ? <LoadingState label="audit events" /> : query.isError ? <ErrorState error={query.error} retry={() => void query.refetch()} /> : rows.length ? <div className="admin-billing-table-wrap"><table className="admin-billing-table"><caption>Billing audit events (latest 500)</caption><thead><tr><th>Event</th><th>Actor</th><th>Subscription / invoice / transaction</th><th>Reason</th><th>Time</th></tr></thead><tbody>{rows.map((event) => <tr key={event.id}><th scope="row">{label(event.event_type)}</th><td>{shortId(event.actor_user_id)}</td><td>{event.subscription_id && <Link to={`/admin/billing/subscriptions/${event.subscription_id}`}>Subscription {shortId(event.subscription_id)}</Link>}{event.invoice_id && <Link to={`/admin/billing/invoices/${event.invoice_id}`}>Invoice {shortId(event.invoice_id)}</Link>}{event.transaction_id && <span>Transaction {shortId(event.transaction_id)}</span>}{!event.subscription_id && !event.invoice_id && !event.transaction_id && '—'}</td><td>{safeAuditReason(event) ?? '—'}</td><td>{dateTime(event.created_at)}</td></tr>)}</tbody></table></div> : <EmptyState title="No audit events found">Audit data comes from backend records only. No history is synthesized.</EmptyState>}{visibleLimitNote()}</AdminBillingShell>;
}
