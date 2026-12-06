import type { BillingCycle, InvoiceStatus, PaymentStatus, Subscription, SubscriptionPlan, SubscriptionStatus } from '../subscriptions/types';
import type { Invoice, PaymentTransaction } from '../subscriptions/types';

export type { BillingCycle, InvoiceStatus, PaymentStatus, Subscription, SubscriptionPlan, SubscriptionStatus, Invoice, PaymentTransaction };

export interface PlanWrite {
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
  is_active: boolean;
}

export interface BillingAuditEvent {
  id: string;
  actor_user_id: string | null;
  subscription_id: string | null;
  invoice_id: string | null;
  transaction_id: string | null;
  event_type: string;
  details: Record<string, string | number | boolean | null>;
  created_at: string;
}

export interface RenewalStatus {
  due: number;
}
