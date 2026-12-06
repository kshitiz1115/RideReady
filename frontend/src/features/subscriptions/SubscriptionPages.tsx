import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { ApiRequestError } from '../../lib/api';
import {
  useAddFamilyMember,
  useCancelSubscription,
  useChangeSubscriptionPlan,
  useCreateSubscription,
  useFamilyMembers,
  useMySubscriptions,
  usePauseSubscription,
  usePayInvoice,
  useRemoveFamilyMember,
  useResumeSubscription,
  useSubscription,
  useSubscriptionInvoices,
  useSubscriptionPayments,
  useSubscriptionPlans,
  useSubscriptionUsage,
} from './api';
import type {
  FamilyMember,
  Invoice,
  PaymentStatus,
  Subscription,
  SubscriptionPlan,
  SubscriptionStatus,
} from './types';
import './subscription.css';

function statusMessage(error: unknown): string {
  if (error instanceof ApiRequestError) {
    if (error.statusCode === 401) return 'Your session expired. Sign in again to continue.';
    if (error.statusCode === 403) return 'Your account does not have permission to access this billing information.';
    if (error.statusCode === 404) return error.message || 'This subscription or billing record was not found for your account.';
    if (error.statusCode === 422) return error.message || 'Please check the submitted details.';
    return error.message;
  }
  return error instanceof Error ? error.message : 'MobilityMate could not complete this request. Please try again.';
}

function ErrorPanel({ error, retry, actionLabel = 'Try again' }: { error: unknown; retry: () => void; actionLabel?: string }) {
  return <div className="subscription-error" role="alert"><p>{statusMessage(error)}</p><button className="button button-secondary" type="button" onClick={retry}>{actionLabel}</button></div>;
}

function LoadingPanel({ label }: { label: string }) {
  return <div className="subscription-loading" role="status" aria-label={`Loading ${label}`}><span /><span /><span /></div>;
}

function EmptyPanel({ title, detail, action }: { title: string; detail: string; action?: ReactNode }) {
  return <div className="subscription-empty"><span aria-hidden="true">✳</span><h2>{title}</h2><p>{detail}</p>{action}</div>;
}

function money(amount: string | number, currency: string): string {
  try {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(amount));
  } catch {
    return `${currency} ${amount}`;
  }
}

function billingInterval(cycle: string, count: number): string {
  const unit = cycle === 'weekly' ? 'week' : cycle === 'monthly' ? 'month' : 'year';
  return count === 1 ? `per ${unit}` : `every ${count} ${unit}s`;
}

function dateLabel(value: string | null): string {
  if (!value) return 'Not scheduled';
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? 'Date unavailable' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function labelStatus(value: string): string {
  return value.replaceAll('_', ' ');
}

function keyForPayment(): string {
  return globalThis.crypto?.randomUUID?.() ?? `mm-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

const openSubscriptionStatuses: SubscriptionStatus[] = ['pending', 'trialing', 'active', 'past_due', 'grace_period', 'paused'];

function latestCurrent(subscriptions: Subscription[] | undefined): Subscription | undefined {
  return subscriptions?.find((subscription) => openSubscriptionStatuses.includes(subscription.status));
}

function currentPlan(plans: SubscriptionPlan[] | undefined, id: string): SubscriptionPlan | undefined {
  return plans?.find((plan) => plan.id === id);
}

function PlanCard({ plan, onChoose, chosen = false, disabled = false }: {
  plan: SubscriptionPlan;
  onChoose?: () => void;
  chosen?: boolean;
  disabled?: boolean;
}) {
  return <article className={`subscription-plan-card${chosen ? ' selected' : ''}`}>
    <div className="subscription-plan-top"><div><p className="subscription-eyebrow">{plan.is_family_plan ? 'FAMILY PLAN' : 'INDIVIDUAL PLAN'}</p><h2>{plan.name}</h2></div>{chosen && <span className="subscription-badge">Selected</span>}</div>
    {plan.description && <p className="subscription-plan-description">{plan.description}</p>}
    <p className="subscription-price"><strong>{money(plan.price, plan.currency)}</strong><span>{billingInterval(plan.billing_cycle, plan.billing_cycle_count)}</span></p>
    <dl className="subscription-plan-facts">
      <div><dt>Ride allowance</dt><dd>{plan.ride_allowance === null ? 'Unlimited' : `${plan.ride_allowance} rides per billing period`}</dd></div>
      <div><dt>Family support</dt><dd>{plan.is_family_plan ? `Yes · up to ${plan.max_dependents} dependents` : 'Not included'}</dd></div>
      {plan.is_family_plan && <div><dt>Allowance sharing</dt><dd>{plan.shared_ride_allowance ? 'Shared across members' : 'Separate member allowances'}</dd></div>}
    </dl>
    {plan.benefits.length > 0 && <ul className="subscription-benefits">{plan.benefits.map((benefit) => <li key={benefit}>{benefit}</li>)}</ul>}
    {onChoose && <button className="button button-primary" type="button" onClick={onChoose} disabled={disabled}>{disabled ? 'Unavailable' : 'Choose this plan'} <span aria-hidden="true">→</span></button>}
  </article>;
}

function PageHeader({ eyebrow, title, detail, children }: { eyebrow: string; title: string; detail: string; children?: ReactNode }) {
  return <header className="subscription-page-heading"><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p>{detail}</p>{children}</header>;
}

export function SubscriptionOverviewPage() {
  const navigate = useNavigate();
  const plans = useSubscriptionPlans();
  const subscriptions = useMySubscriptions();
  const current = latestCurrent(subscriptions.data);
  const plansError = plans.isError;
  const subscriptionsError = subscriptions.isError;
  return <section className="subscription-page section-wrap" aria-labelledby="subscription-overview-title">
    <PageHeader eyebrow="MEMBERSHIP OPTIONS" title="Subscriptions" detail="Compare the mobility plans currently available to your account." />
    {subscriptions.isLoading ? <LoadingPanel label="your subscriptions" /> : subscriptionsError ? <ErrorPanel error={subscriptions.error} retry={() => void subscriptions.refetch()} /> : current && <div className="subscription-current-notice" role="status"><strong>An existing subscription is {labelStatus(current.status)}.</strong><span>Manage it before starting another plan.</span><Link className="text-link" to="/passenger/subscriptions/manage">Manage subscription →</Link></div>}
    <div className="subscription-section-title"><div><p className="subscription-eyebrow">AVAILABLE PLANS</p><h2>Choose what works for you</h2></div><Link className="text-link" to="/passenger/subscriptions/manage">Manage subscription</Link></div>
    {plans.isLoading ? <LoadingPanel label="plans" /> : plansError ? <ErrorPanel error={plans.error} retry={() => void plans.refetch()} /> : plans.data?.length ? <div className="subscription-plans-grid">{plans.data.map((plan) => <PlanCard key={plan.id} plan={plan} onChoose={() => navigate(`/passenger/subscriptions/checkout/${encodeURIComponent(plan.id)}`)} disabled={Boolean(current) || subscriptions.isError} />)}</div> : <EmptyPanel title="No plans are available right now" detail="Please check back later. No subscription plan has been added for purchase." />}
  </section>;
}

function DemoNotice() {
  return <aside className="subscription-demo-notice" role="note"><span aria-hidden="true">!</span><div><strong>DEMO PAYMENT — NO REAL MONEY WILL BE CHARGED.</strong><p>This development checkout uses the configured payment simulator. Do not enter card, banking, UPI, or other payment credentials.</p></div></aside>;
}

function PaymentState({ status, message }: { status: PaymentStatus; message?: string | null }) {
  const labels: Record<PaymentStatus, string> = {
    pending: 'Payment pending',
    succeeded: 'Payment successful',
    failed: 'Payment failed',
    cancelled: 'Payment cancelled',
    partially_refunded: 'Partially refunded',
    refunded: 'Refunded',
  };
  return <div className={`subscription-payment-state payment-${status}`} role={status === 'failed' ? 'alert' : 'status'}><strong>{labels[status]}</strong>{message && <p>{message}</p>}</div>;
}

export function SubscriptionCheckoutPage() {
  const { planId = '' } = useParams();
  const plans = useSubscriptionPlans();
  const mySubscriptions = useMySubscriptions();
  const create = useCreateSubscription();
  const pay = usePayInvoice();
  const [searchParams, setSearchParams] = useSearchParams();
  const subscriptionId = searchParams.get('subscriptionId') ?? '';
  const subscription = useSubscription(subscriptionId);
  const invoices = useSubscriptionInvoices(subscriptionId);
  const payments = useSubscriptionPayments(subscriptionId);
  const [paymentState, setPaymentState] = useState<Awaited<ReturnType<typeof pay.mutateAsync>> | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState(keyForPayment);
  const [pageError, setPageError] = useState<unknown>(null);
  const plan = useMemo(() => currentPlan(plans.data, planId), [plans.data, planId]);
  const existing = latestCurrent(mySubscriptions.data);
  const invoice = invoices.data?.find((item) => ['open', 'past_due', 'failed'].includes(item.status)) ?? invoices.data?.[0];
  const recordedPayment = payments.data?.filter((item) => item.invoice_id === invoice?.id).at(0);
  const result = paymentState ?? recordedPayment;

  async function beginCheckout() {
    setPageError(null);
    try {
      const created = await create.mutateAsync(planId);
      setSearchParams({ subscriptionId: created.id });
    } catch (error) {
      setPageError(error);
    }
  }

  async function submitPayment() {
    if (!subscriptionId || !invoice) return;
    setPageError(null);
    try {
      const payment = await pay.mutateAsync({ invoiceId: invoice.id, subscriptionId, key: idempotencyKey });
      setPaymentState(payment);
      if (payment.status === 'failed') setIdempotencyKey(keyForPayment());
    } catch (error) {
      setPageError(error);
    }
  }

  const loadingPlan = plans.isLoading || mySubscriptions.isLoading;
  if (loadingPlan) return <section className="subscription-page section-wrap"><PageHeader eyebrow="SECURE CHECKOUT" title="Review your plan" detail="Loading the current plan details." /><LoadingPanel label="checkout" /></section>;
  if (plans.isError) return <section className="subscription-page section-wrap"><PageHeader eyebrow="SECURE CHECKOUT" title="Review your plan" detail="We could not load the selected plan." /><ErrorPanel error={plans.error} retry={() => void plans.refetch()} /></section>;
  if (mySubscriptions.isError) return <section className="subscription-page section-wrap"><PageHeader eyebrow="SECURE CHECKOUT" title="Review your plan" detail="We could not verify whether you already have a subscription." /><ErrorPanel error={mySubscriptions.error} retry={() => void mySubscriptions.refetch()} /></section>;
  if (!plan) return <section className="subscription-page section-wrap"><PageHeader eyebrow="SECURE CHECKOUT" title="Plan unavailable" detail="This plan is no longer available for purchase." /><EmptyPanel title="Plan unavailable" detail="Return to the subscription list to review active plans." action={<Link className="button button-primary" to="/passenger/subscriptions">View available plans</Link>} /></section>;

  return <section className="subscription-page section-wrap" aria-labelledby="subscription-checkout-title">
    <Link className="text-link" to="/passenger/subscriptions">← All plans</Link>
    <PageHeader eyebrow="CHECKOUT" title="Review your plan" detail="Your subscription remains pending until the backend confirms a successful payment." />
    <DemoNotice />
    <div className="subscription-checkout-grid">
      <PlanCard plan={plan} chosen />
      <section className="subscription-checkout-panel" aria-labelledby="checkout-summary-title">
        <p className="subscription-eyebrow">ORDER SUMMARY</p><h2 id="checkout-summary-title">{subscriptionId ? 'Subscription invoice' : 'Before you continue'}</h2>
        <dl className="subscription-summary-facts">
          <div><dt>Plan</dt><dd>{plan.name}</dd></div>
          <div><dt>Billing interval</dt><dd>{billingInterval(plan.billing_cycle, plan.billing_cycle_count)}</dd></div>
          <div><dt>Ride allowance</dt><dd>{plan.ride_allowance === null ? 'Unlimited' : `${plan.ride_allowance} rides`}</dd></div>
          {plan.is_family_plan && <div><dt>Family</dt><dd>Up to {plan.max_dependents} dependents</dd></div>}
          <div className="summary-total"><dt>{invoice ? 'Invoice total' : 'Plan price · invoice pending'}</dt><dd>{invoice ? money(invoice.total_amount, invoice.currency) : money(plan.price, plan.currency)}</dd></div>
        </dl>
        {pageError !== null && <ErrorPanel error={pageError} retry={() => setPageError(null)} actionLabel="Dismiss" />}
        {!subscriptionId && existing && <div className="subscription-current-notice"><strong>Another subscription is already {labelStatus(existing.status)}.</strong><Link className="text-link" to="/passenger/subscriptions/manage">Manage your subscription</Link></div>}
        {!subscriptionId && !existing && <button className="button button-primary subscription-full-button" type="button" onClick={() => void beginCheckout()} disabled={create.isPending || mySubscriptions.isError}>{create.isPending ? 'Creating subscription…' : 'Create pending subscription'} <span aria-hidden="true">→</span></button>}
        {subscriptionId && (subscription.isLoading || invoices.isLoading) && <LoadingPanel label="invoice" />}
        {(subscription.isError || invoices.isError) && <ErrorPanel error={subscription.error ?? invoices.error} retry={() => { void subscription.refetch(); void invoices.refetch(); }} />}
        {payments.isError && <ErrorPanel error={payments.error} retry={() => void payments.refetch()} />}
        {subscription.data && <p className="subscription-checkout-status">Subscription status from server: <span className={`subscription-badge status-${subscription.data.status}`}>{labelStatus(subscription.data.status)}</span></p>}
        {subscriptionId && !invoices.isLoading && !invoices.isError && !invoice && <EmptyPanel title="Invoice unavailable" detail="The subscription was created, but no invoice is available to pay. Contact support before trying again." />}
        {invoice && subscription.data?.plan_id === planId && <>
          {pay.isPending && <p className="subscription-checkout-status" role="status">Payment initiated — waiting for the backend simulator response.</p>}
          {result && <PaymentState status={result.status} message={result.failure_description} />}
          {!result || result.status === 'failed' || result.status === 'cancelled' ? <button className="button button-primary subscription-full-button" type="button" onClick={() => void submitPayment()} disabled={pay.isPending || !subscription.data || subscription.data.status === 'active'}>{pay.isPending ? 'Submitting demo payment…' : result?.status === 'failed' ? 'Retry demo payment' : 'Submit demo payment'} <span aria-hidden="true">→</span></button> : result.status === 'pending' ? <button className="button button-secondary subscription-full-button" type="button" onClick={() => { void payments.refetch(); void invoices.refetch(); }} disabled={payments.isFetching}>Refresh payment status</button> : null}
          {result?.status === 'succeeded' && subscription.data?.status === 'active' && <div className="subscription-success"><strong>Your subscription is active.</strong><p>The backend confirmed successful payment and activation.</p><Link className="text-link" to="/passenger/subscriptions/manage">Manage subscription →</Link></div>}
          {result?.status === 'succeeded' && subscription.data?.status !== 'active' && <div className="subscription-payment-state payment-pending" role="status"><strong>Payment returned as successful.</strong><p>Waiting for subscription status to refresh from the backend. It will not be marked active until that response confirms activation.</p><button className="button button-secondary" type="button" onClick={() => { void subscription.refetch(); void invoices.refetch(); void payments.refetch(); }}>Refresh subscription status</button></div>}
        </>}
        {invoice && subscription.data && subscription.data.plan_id !== planId && <div className="subscription-payment-state payment-failed" role="alert"><strong>Plan does not match this checkout.</strong><p>Return to subscription management to continue with the subscription attached to this invoice.</p><Link className="text-link" to="/passenger/subscriptions/manage">Manage subscriptions →</Link></div>}
      </section>
    </div>
  </section>;
}

function UsagePanel({ subscriptionId }: { subscriptionId: string }) {
  const usage = useSubscriptionUsage(subscriptionId);
  if (usage.isLoading) return <section className="subscription-panel"><h2>Ride allowance</h2><LoadingPanel label="ride usage" /></section>;
  if (usage.isError) return <section className="subscription-panel"><h2>Ride allowance</h2><ErrorPanel error={usage.error} retry={() => void usage.refetch()} /></section>;
  if (!usage.data) return null;
  const value = usage.data;
  return <section className="subscription-panel" aria-labelledby="usage-title"><p className="subscription-eyebrow">CURRENT PERIOD</p><h2 id="usage-title">Ride allowance</h2>
    <dl className="subscription-usage-grid">
      <div><dt>Total allowance</dt><dd>{value.ride_allowance === null ? 'Unlimited' : value.ride_allowance}</dd></div>
      <div><dt>Used</dt><dd>{value.used}</dd></div>
      <div><dt>Reserved</dt><dd>{value.reserved}</dd></div>
      <div><dt>Remaining</dt><dd>{value.remaining === null ? 'Unlimited' : value.remaining}</dd></div>
      <div><dt>Period</dt><dd>{dateLabel(value.current_period_start)} – {dateLabel(value.current_period_end)}</dd></div>
    </dl>
    <p className="subscription-muted">Usage may be reserved after assignment acceptance and released after eligible cancellation. Ride-completion finalization is not yet supported by the backend.</p>
  </section>;
}

type DialogAction = 'pause' | 'resume' | 'cancel' | 'plan';
function ConfirmationDialog({ title, children, onClose, onConfirm, confirming, confirmLabel, destructive = false, confirmDisabled = false }: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  onConfirm: () => void;
  confirming: boolean;
  confirmLabel: string;
  destructive?: boolean;
  confirmDisabled?: boolean;
}) {
  const dialogRef = useRef<HTMLElement>(null);
  const closeRef = useRef(onClose);
  useEffect(() => { closeRef.current = onClose; }, [onClose]);
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const getFocusable = () => Array.from(dialog.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href]'));
    getFocusable()[0]?.focus();
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeRef.current();
        return;
      }
      if (event.key !== 'Tab') return;
      const focusable = getFocusable();
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    dialog.addEventListener('keydown', handleKeyDown);
    return () => dialog.removeEventListener('keydown', handleKeyDown);
  }, []);
  return <div className="subscription-dialog-backdrop"><section ref={dialogRef} className="subscription-dialog" role="dialog" aria-modal="true" aria-labelledby="subscription-dialog-title">
    <h2 id="subscription-dialog-title">{title}</h2><div className="subscription-dialog-content">{children}</div>
    <div className="subscription-dialog-actions"><button className="button button-secondary" type="button" onClick={onClose} disabled={confirming}>Go back</button><button className={`button ${destructive ? 'button-danger' : 'button-primary'}`} type="button" onClick={onConfirm} disabled={confirming || confirmDisabled}>{confirming ? 'Saving…' : confirmLabel}</button></div>
  </section></div>;
}

export function SubscriptionManagePage() {
  const subscriptions = useMySubscriptions();
  const plans = useSubscriptionPlans();
  const subscription = latestCurrent(subscriptions.data);
  const pause = usePauseSubscription();
  const resume = useResumeSubscription();
  const cancel = useCancelSubscription();
  const change = useChangeSubscriptionPlan();
  const [dialog, setDialog] = useState<DialogAction | null>(null);
  const [cancelAtPeriodEnd, setCancelAtPeriodEnd] = useState(true);
  const [reason, setReason] = useState('');
  const [planId, setPlanId] = useState('');
  const [feedback, setFeedback] = useState('');
  const [actionError, setActionError] = useState<unknown>(null);
  const activePlan = subscription ? currentPlan(plans.data, subscription.plan_id) : undefined;
  const pendingPlan = subscription?.pending_plan_id ? currentPlan(plans.data, subscription.pending_plan_id) : undefined;
  const isPending = pause.isPending || resume.isPending || cancel.isPending || change.isPending;

  async function confirmAction() {
    if (!subscription || !dialog) return;
    setActionError(null);
    setFeedback('');
    try {
      if (dialog === 'pause') await pause.mutateAsync({ id: subscription.id });
      if (dialog === 'resume') await resume.mutateAsync({ id: subscription.id });
      if (dialog === 'cancel') await cancel.mutateAsync({ id: subscription.id, cancelAtPeriodEnd, reason });
      if (dialog === 'plan') await change.mutateAsync({ id: subscription.id, planId });
      setFeedback(dialog === 'plan' ? 'Plan change scheduled for your next renewal.' : dialog === 'cancel' ? (cancelAtPeriodEnd ? 'Cancellation scheduled for the end of this billing period.' : 'Subscription cancelled.') : `Subscription ${dialog === 'pause' ? 'paused' : 'resumed'}.`);
      setDialog(null);
    } catch (error) {
      setActionError(error);
    }
  }

  if (subscriptions.isLoading) return <section className="subscription-page section-wrap"><PageHeader eyebrow="SUBSCRIPTION MANAGEMENT" title="Manage your plan" detail="Loading your subscription." /><LoadingPanel label="subscription" /></section>;
  if (subscriptions.isError) return <section className="subscription-page section-wrap"><PageHeader eyebrow="SUBSCRIPTION MANAGEMENT" title="Manage your plan" detail="We could not load your subscription." /><ErrorPanel error={subscriptions.error} retry={() => void subscriptions.refetch()} /></section>;
  if (!subscription) return <section className="subscription-page section-wrap"><PageHeader eyebrow="SUBSCRIPTION MANAGEMENT" title="Manage your plan" detail="Review available options or return when you have a subscription." /><EmptyPanel title="No current subscription" detail="Choose a plan to get started. Past or cancelled subscription records remain in your account history." action={<Link className="button button-primary" to="/passenger/subscriptions">Compare plans</Link>} /></section>;

  return <section className="subscription-page section-wrap" aria-labelledby="subscription-manage-title">
    <PageHeader eyebrow="SUBSCRIPTION MANAGEMENT" title="Manage your plan" detail="Your account’s current subscription details and available actions." />
    {feedback && <p className="subscription-success" role="status">{feedback}</p>}
    {actionError !== null && <ErrorPanel error={actionError} retry={() => setActionError(null)} actionLabel="Dismiss" />}
    <div className="subscription-management-grid">
      <section className="subscription-panel subscription-current-plan"><p className="subscription-eyebrow">CURRENT SUBSCRIPTION</p><div className="subscription-card-title"><div><h2 id="subscription-manage-title">{activePlan?.name ?? 'Your subscription'}</h2><p>{labelStatus(subscription.status)}</p></div><span className={`subscription-badge status-${subscription.status}`}>{labelStatus(subscription.status)}</span></div>
        <dl className="subscription-facts">
          <div><dt>Price snapshot</dt><dd>{money(subscription.price_snapshot, subscription.currency_snapshot)} {billingInterval(subscription.billing_cycle_snapshot, subscription.billing_cycle_count_snapshot)}</dd></div>
          <div><dt>Billing period</dt><dd>{dateLabel(subscription.current_period_start)} – {dateLabel(subscription.current_period_end)}</dd></div>
          <div><dt>Next renewal</dt><dd>{dateLabel(subscription.next_renewal_at)}</dd></div>
          <div><dt>Family membership</dt><dd>{subscription.family_enabled_snapshot ? `Included · up to ${subscription.max_dependents_snapshot} dependents` : 'Not included'}</dd></div>
          {subscription.cancel_at_period_end && <div><dt>Cancellation effective</dt><dd>{dateLabel(subscription.cancellation_effective_at)}</dd></div>}
          {pendingPlan && <div><dt>Scheduled plan change</dt><dd>{pendingPlan.name} at the next renewal</dd></div>}
        </dl>
        <div className="subscription-action-row">
          {subscription.status === 'active' && <button className="button button-secondary" type="button" onClick={() => setDialog('pause')} disabled={isPending}>Pause subscription</button>}
          {subscription.status === 'paused' && <button className="button button-primary" type="button" onClick={() => setDialog('resume')} disabled={isPending}>Resume subscription</button>}
          {!['cancelled', 'expired'].includes(subscription.status) && !subscription.cancel_at_period_end && <button className="button button-danger" type="button" onClick={() => { setReason(''); setDialog('cancel'); }} disabled={isPending}>Cancel subscription</button>}
          {['active', 'past_due', 'grace_period'].includes(subscription.status) && <Link className="button button-secondary" to="/passenger/subscriptions/billing">View billing</Link>}
        </div>
      </section>
      <UsagePanel subscriptionId={subscription.id} />
    </div>
    {plans.isLoading ? <LoadingPanel label="plan options" /> : plans.isError ? <ErrorPanel error={plans.error} retry={() => void plans.refetch()} /> : ['active', 'past_due', 'grace_period'].includes(subscription.status) && <section className="subscription-panel subscription-change-plan"><p className="subscription-eyebrow">FUTURE BILLING</p><h2>Change plan</h2><p className="subscription-muted">The backend schedules plan changes for the next renewal and applies the new terms only after payment succeeds.</p>
      {subscription.pending_plan_id ? <p className="subscription-current-notice">A plan change is already scheduled. Contact support to change it again.</p> : <div className="subscription-inline-form"><label htmlFor="new-plan">Available plan</label><select id="new-plan" value={planId} onChange={(event) => setPlanId(event.target.value)}><option value="">Choose a plan</option>{(plans.data ?? []).filter((item) => item.id !== subscription.plan_id).map((item) => <option key={item.id} value={item.id}>{item.name} · {money(item.price, item.currency)} {billingInterval(item.billing_cycle, item.billing_cycle_count)}</option>)}</select><button className="button button-primary" type="button" onClick={() => setDialog('plan')} disabled={!planId || isPending}>Schedule plan change</button></div>}
    </section>}
    <nav className="subscription-shortcuts" aria-label="Subscription pages"><Link to="/passenger/subscriptions/billing">Invoices and payment history →</Link>{subscription.family_enabled_snapshot && <Link to="/passenger/subscriptions/family">Manage family members →</Link>}</nav>
    {dialog === 'pause' && <ConfirmationDialog title="Pause this subscription?" onClose={() => setDialog(null)} onConfirm={() => void confirmAction()} confirming={isPending} confirmLabel="Pause subscription"><p>Your subscription will be paused through the backend. You can resume it later; resuming shifts the billing period by the pause duration.</p></ConfirmationDialog>}
    {dialog === 'resume' && <ConfirmationDialog title="Resume this subscription?" onClose={() => setDialog(null)} onConfirm={() => void confirmAction()} confirming={isPending} confirmLabel="Resume subscription"><p>The backend will reactivate this paused subscription and adjust its current period.</p></ConfirmationDialog>}
    {dialog === 'cancel' && <ConfirmationDialog title="Cancel subscription" onClose={() => setDialog(null)} onConfirm={() => void confirmAction()} confirming={isPending} confirmLabel="Confirm cancellation" destructive confirmDisabled={reason.trim().length < 3}>
      <p>Cancellation does not automatically issue a refund. Choose when it takes effect.</p><fieldset className="subscription-radio-group"><legend>Cancellation timing</legend><label><input type="radio" name="cancel-timing" checked={cancelAtPeriodEnd} onChange={() => setCancelAtPeriodEnd(true)} /> At the end of this billing period ({dateLabel(subscription.current_period_end)})</label><label><input type="radio" name="cancel-timing" checked={!cancelAtPeriodEnd} onChange={() => setCancelAtPeriodEnd(false)} /> Immediately</label></fieldset>
      <label className="subscription-field" htmlFor="cancel-reason">Reason (required)<textarea id="cancel-reason" value={reason} maxLength={500} minLength={3} onChange={(event) => setReason(event.target.value)} /></label>
    </ConfirmationDialog>}
    {dialog === 'plan' && <ConfirmationDialog title="Schedule this plan change?" onClose={() => setDialog(null)} onConfirm={() => void confirmAction()} confirming={isPending} confirmLabel="Schedule change"><p>{currentPlan(plans.data, planId)?.name} will take effect at the next renewal after payment succeeds.</p></ConfirmationDialog>}
  </section>;
}

function SubscriptionPicker({ subscriptions, selected, onChange }: { subscriptions: Subscription[]; selected: string; onChange: (id: string) => void }) {
  if (!subscriptions.length) return null;
  return <label className="subscription-picker" htmlFor="billing-subscription"><span>Subscription</span><select id="billing-subscription" value={selected} onChange={(event) => onChange(event.target.value)}>{subscriptions.map((item) => <option key={item.id} value={item.id}>{item.id.slice(0, 8)} · {labelStatus(item.status)}</option>)}</select></label>;
}

function InvoiceList({ invoices, loading, error, retry }: { invoices: Invoice[]; loading: boolean; error: unknown; retry: () => void }) {
  if (loading) return <LoadingPanel label="invoices" />;
  if (error) return <ErrorPanel error={error} retry={retry} />;
  if (!invoices.length) return <EmptyPanel title="No invoices yet" detail="Invoices will appear here when they are issued by the billing service." />;
  return <div className="subscription-table-wrap"><table className="subscription-table"><caption>Invoice history</caption><thead><tr><th scope="col">Invoice</th><th scope="col">Billing period</th><th scope="col">Issued</th><th scope="col">Due</th><th scope="col">Total</th><th scope="col">Status</th></tr></thead><tbody>{invoices.map((invoice) => <tr key={invoice.id}><th scope="row">{invoice.invoice_number}</th><td>{invoice.period_start ? dateLabel(invoice.period_start) : '—'}{invoice.period_end ? ` – ${dateLabel(invoice.period_end)}` : ''}</td><td>{dateLabel(invoice.issued_at)}</td><td>{dateLabel(invoice.due_at)}</td><td>{money(invoice.total_amount, invoice.currency)}</td><td><span className={`subscription-badge status-${invoice.status}`}>{labelStatus(invoice.status)}</span></td></tr>)}</tbody></table></div>;
}

function PaymentList({ payments, loading, error, retry }: { payments: ReturnType<typeof useSubscriptionPayments>['data']; loading: boolean; error: unknown; retry: () => void }) {
  if (loading) return <LoadingPanel label="payments" />;
  if (error) return <ErrorPanel error={error} retry={retry} />;
  if (!payments?.length) return <EmptyPanel title="No payment attempts yet" detail="Payment attempts returned by the service will appear here. No payment method is stored by this demo." />;
  return <div className="subscription-table-wrap"><table className="subscription-table"><caption>Payment attempts</caption><thead><tr><th scope="col">Reference</th><th scope="col">Date</th><th scope="col">Amount</th><th scope="col">Provider</th><th scope="col">Status</th></tr></thead><tbody>{payments.map((payment) => <tr key={payment.id}><th scope="row">{payment.provider_reference ?? payment.id.slice(0, 8)}</th><td>{dateLabel(payment.processed_at ?? payment.created_at)}</td><td>{money(payment.amount, payment.currency)}</td><td>{payment.provider}{payment.is_simulated ? ' · demo' : ''}</td><td><span className={`subscription-badge status-${payment.status}`}>{labelStatus(payment.status)}</span>{payment.failure_description && <small className="subscription-table-detail">{payment.failure_description}</small>}</td></tr>)}</tbody></table></div>;
}

export function SubscriptionBillingPage() {
  const subscriptions = useMySubscriptions();
  const [selectedId, setSelectedId] = useState('');
  const available = subscriptions.data ?? [];
  const subscription = available.find((item) => item.id === selectedId) ?? latestCurrent(available) ?? available[0];
  const id = subscription?.id ?? '';
  const invoices = useSubscriptionInvoices(id);
  const payments = useSubscriptionPayments(id);
  if (subscriptions.isLoading) return <section className="subscription-page section-wrap"><PageHeader eyebrow="BILLING" title="Invoices and payment history" detail="Loading your billing records." /><LoadingPanel label="subscriptions" /></section>;
  if (subscriptions.isError) return <section className="subscription-page section-wrap"><PageHeader eyebrow="BILLING" title="Invoices and payment history" detail="We could not load your billing records." /><ErrorPanel error={subscriptions.error} retry={() => void subscriptions.refetch()} /></section>;
  return <section className="subscription-page section-wrap" aria-labelledby="subscription-billing-title">
    <PageHeader eyebrow="BILLING" title="Invoices and payment history" detail="Billing records returned for your own subscriptions. Invoice PDF and email delivery are not available." />
    {subscription ? <>
      <SubscriptionPicker subscriptions={available} selected={id} onChange={setSelectedId} />
      <section className="subscription-panel"><p className="subscription-eyebrow">INVOICES</p><h2 id="subscription-billing-title">Invoice history</h2><InvoiceList invoices={invoices.data ?? []} loading={invoices.isLoading} error={invoices.error} retry={() => void invoices.refetch()} /></section>
      <section className="subscription-panel"><p className="subscription-eyebrow">PAYMENT ATTEMPTS</p><h2>Payment history</h2><PaymentList payments={payments.data} loading={payments.isLoading} error={payments.error} retry={() => void payments.refetch()} /></section>
    </> : <EmptyPanel title="No subscription billing records" detail="When you start a subscription, its invoices and payment attempts will be listed here." action={<Link className="button button-primary" to="/passenger/subscriptions">View plans</Link>} />}
  </section>;
}

function FamilyMemberRow({ member, onRemove, removing }: { member: FamilyMember; onRemove: () => void; removing: boolean }) {
  return <li className="subscription-family-row"><div><strong>Member account {member.user_id.slice(0, 8)}</strong><span>Profile {member.passenger_profile_id.slice(0, 8)}</span><small>Added {dateLabel(member.added_at)}{member.removed_at ? ` · removed ${dateLabel(member.removed_at)}` : ''}</small></div><span className={`subscription-badge status-${member.status}`}>{labelStatus(member.status)}</span>{member.status === 'active' && <button className="button button-danger" type="button" onClick={onRemove} disabled={removing}>{removing ? 'Removing…' : 'Remove'}</button>}</li>;
}

export function SubscriptionFamilyPage() {
  const { user } = useAuth();
  const subscriptions = useMySubscriptions();
  const plans = useSubscriptionPlans();
  const current = latestCurrent(subscriptions.data);
  const familySubscription = current?.family_enabled_snapshot ? current : undefined;
  const members = useFamilyMembers(familySubscription?.id ?? '');
  const usage = useSubscriptionUsage(familySubscription?.id ?? '');
  const add = useAddFamilyMember();
  const remove = useRemoveFamilyMember();
  const [dependentId, setDependentId] = useState('');
  const [removeTarget, setRemoveTarget] = useState<FamilyMember | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [feedback, setFeedback] = useState('');
  const activeCount = (members.data ?? []).filter((member) => member.status === 'active').length;
  const capacity = familySubscription ? Math.max(0, familySubscription.max_dependents_snapshot - activeCount) : 0;
  const familyPlan = familySubscription ? currentPlan(plans.data, familySubscription.plan_id) : undefined;

  async function addMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!familySubscription || !dependentId.trim()) return;
    setError(null); setFeedback('');
    try {
      await add.mutateAsync({ id: familySubscription.id, dependentUserId: dependentId.trim() });
      setDependentId('');
      setFeedback('Family member added. Their active caregiver relationship and booking permission were verified by the backend.');
    } catch (cause) { setError(cause); }
  }

  async function removeMember() {
    if (!familySubscription || !removeTarget) return;
    setError(null); setFeedback('');
    try {
      await remove.mutateAsync({ id: familySubscription.id, userId: removeTarget.user_id });
      setRemoveTarget(null);
      setFeedback('Family membership removed.');
    } catch (cause) { setError(cause); }
  }

  if (subscriptions.isLoading) return <section className="subscription-page section-wrap"><PageHeader eyebrow="FAMILY MEMBERSHIP" title="Manage family" detail="Loading your subscription." /><LoadingPanel label="subscription" /></section>;
  if (subscriptions.isError) return <section className="subscription-page section-wrap"><PageHeader eyebrow="FAMILY MEMBERSHIP" title="Manage family" detail="We could not load the subscription." /><ErrorPanel error={subscriptions.error} retry={() => void subscriptions.refetch()} /></section>;
  if (!familySubscription) return <section className="subscription-page section-wrap"><PageHeader eyebrow="FAMILY MEMBERSHIP" title="Manage family" detail="Family membership is available only on a current family-enabled plan." /><EmptyPanel title="Family plan required" detail="Choose a family plan or schedule an eligible plan change to manage dependents." action={<Link className="button button-primary" to="/passenger/subscriptions">Compare plans</Link>} /></section>;

  return <section className="subscription-page section-wrap" aria-labelledby="subscription-family-title">
    <PageHeader eyebrow="FAMILY MEMBERSHIP" title="Manage family" detail="Only the subscription owner can manage membership. Eligible dependents must already have an approved caregiver relationship with booking permission." />
    {feedback && <p className="subscription-success" role="status">{feedback}</p>}
    {error !== null && <ErrorPanel error={error} retry={() => setError(null)} actionLabel="Dismiss" />}
    <div className="subscription-family-summary subscription-panel"><div><p className="subscription-eyebrow">PRIMARY OWNER</p><h2>{user?.full_name ?? 'You'} <span>(you)</span></h2><p>{familyPlan?.name ?? 'Your family subscription'}</p></div><dl className="subscription-usage-grid"><div><dt>Dependent limit</dt><dd>{familySubscription.max_dependents_snapshot}</dd></div><div><dt>Active dependents</dt><dd>{activeCount}</dd></div><div><dt>Available capacity</dt><dd>{capacity}</dd></div><div><dt>Allowance</dt><dd>{usage.data?.ride_allowance === null ? 'Unlimited' : usage.data?.ride_allowance ?? 'Loading'}</dd></div></dl></div>
    {usage.isError && <ErrorPanel error={usage.error} retry={() => void usage.refetch()} />}
    <section className="subscription-panel"><p className="subscription-eyebrow">AUTHORIZED MEMBERS</p><h2 id="subscription-family-title">Family members</h2>
      {members.isLoading ? <LoadingPanel label="family members" /> : members.isError ? <ErrorPanel error={members.error} retry={() => void members.refetch()} /> : members.data?.length ? <ul className="subscription-family-list">{members.data.map((member) => <FamilyMemberRow key={member.id} member={member} onRemove={() => setRemoveTarget(member)} removing={remove.isPending} />)}</ul> : <EmptyPanel title="No family members yet" detail="Add a dependent who already has an approved caregiver relationship with you and the required booking permission." />}
    </section>
    <section className="subscription-panel"><p className="subscription-eyebrow">ADD A DEPENDENT</p><h2>Add family member</h2><p className="subscription-muted">Use the dependent user ID supplied by that account. This API does not send invitations; the backend verifies caregiver approval and family capacity.</p>
      <form className="subscription-inline-form" onSubmit={(event) => void addMember(event)}><label htmlFor="dependent-user-id">Dependent user ID</label><input id="dependent-user-id" value={dependentId} onChange={(event) => setDependentId(event.target.value)} required maxLength={36} placeholder="UUID" /><button className="button button-primary" type="submit" disabled={add.isPending || capacity === 0}>{add.isPending ? 'Adding…' : capacity === 0 ? 'No capacity available' : 'Add dependent'}</button></form>
      <p className="subscription-muted">The backend enforces the dependent limit and requires an active caregiver relationship with manage-bookings or full permission.</p>
    </section>
    <nav className="subscription-shortcuts" aria-label="Family subscription links"><Link to="/passenger/subscriptions/manage">Back to subscription →</Link><Link to="/passenger/subscriptions/billing">View billing records →</Link></nav>
    {removeTarget && <ConfirmationDialog title="Remove this family member?" onClose={() => setRemoveTarget(null)} onConfirm={() => void removeMember()} confirming={remove.isPending} confirmLabel="Remove member" destructive><p>This revokes the dependent’s subscription membership. It does not change their caregiver relationship.</p><p>Member account {removeTarget.user_id}</p></ConfirmationDialog>}
  </section>;
}
