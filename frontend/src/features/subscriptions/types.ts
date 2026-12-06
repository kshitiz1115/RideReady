export type BillingCycle = 'weekly' | 'monthly' | 'yearly';
export type SubscriptionStatus =
  | 'pending'
  | 'trialing'
  | 'active'
  | 'past_due'
  | 'grace_period'
  | 'paused'
  | 'cancelled'
  | 'expired';
export type PaymentStatus =
  | 'pending'
  | 'succeeded'
  | 'failed'
  | 'cancelled'
  | 'partially_refunded'
  | 'refunded';
export type InvoiceStatus =
  | 'draft'
  | 'open'
  | 'paid'
  | 'past_due'
  | 'void'
  | 'uncollectible'
  | 'failed'
  | 'refunded';

export interface SubscriptionPlan {
  id: string;
  name: string;
  description: string | null;
  price: string;
  currency: string;
  billing_cycle: BillingCycle;
  billing_cycle_count: number;
  ride_allowance: number | null;
  is_family_plan: boolean;
  max_dependents: number;
  shared_ride_allowance: boolean;
  benefits: string[];
  version: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Subscription {
  id: string;
  user_id: string;
  plan_id: string;
  pending_plan_id: string | null;
  status: SubscriptionStatus;
  started_at: string;
  current_period_start: string;
  current_period_end: string;
  next_renewal_at: string | null;
  cancel_at_period_end: boolean;
  cancelled_at: string | null;
  cancellation_effective_at: string | null;
  paused_at: string | null;
  resumed_at: string | null;
  grace_until: string | null;
  retry_count: number;
  price_snapshot: string;
  currency_snapshot: string;
  billing_cycle_snapshot: BillingCycle;
  billing_cycle_count_snapshot: number;
  ride_allowance_snapshot: number | null;
  family_enabled_snapshot: boolean;
  max_dependents_snapshot: number;
  shared_ride_allowance_snapshot: boolean;
  created_at: string;
  updated_at: string;
}

export interface UsageSummary {
  subscription_id: string;
  ride_allowance: number | null;
  used: number;
  reserved: number;
  remaining: number | null;
  shared: boolean;
  current_period_start: string;
  current_period_end: string;
}

export interface Invoice {
  id: string;
  subscription_id: string;
  invoice_number: string;
  status: InvoiceStatus;
  subtotal: string;
  tax_amount: string;
  total_amount: string;
  currency: string;
  issued_at: string;
  due_at: string | null;
  paid_at: string | null;
  period_start: string | null;
  period_end: string | null;
  line_items: Array<Record<string, unknown>>;
  tax_details: Record<string, unknown>;
  created_at: string;
}

export interface PaymentTransaction {
  id: string;
  invoice_id: string;
  original_transaction_id: string | null;
  transaction_type: string;
  status: PaymentStatus;
  amount: string;
  currency: string;
  provider: string;
  provider_reference: string | null;
  processed_at: string | null;
  attempt_number: number;
  payment_method_category: string | null;
  failure_code: string | null;
  failure_description: string | null;
  is_simulated: boolean;
  created_at: string;
}

export interface FamilyMember {
  id: string;
  user_id: string;
  passenger_profile_id: string;
  status: 'pending' | 'active' | 'revoked';
  added_at: string;
  removed_at: string | null;
}
