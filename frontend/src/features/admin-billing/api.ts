import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../auth/AuthContext';
import type { BillingAuditEvent, Invoice, PaymentTransaction, PlanWrite, RenewalStatus, Subscription, SubscriptionPlan } from './types';

export const adminBillingKeys = {
  all: ['admin-billing'] as const,
  plans: ['admin-billing', 'plans'] as const,
  subscriptions: ['admin-billing', 'subscriptions'] as const,
  invoices: ['admin-billing', 'invoices'] as const,
  payments: ['admin-billing', 'payments'] as const,
  audit: ['admin-billing', 'audit'] as const,
  renewals: ['admin-billing', 'renewals'] as const,
};

export function useAdminPlans() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: adminBillingKeys.plans, queryFn: () => apiRequest<SubscriptionPlan[]>('admin/billing/plans') });
}

export function useAdminSubscriptions() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: adminBillingKeys.subscriptions, queryFn: () => apiRequest<Subscription[]>('admin/billing/subscriptions') });
}

export function useAdminInvoices() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: adminBillingKeys.invoices, queryFn: () => apiRequest<Invoice[]>('admin/billing/invoices') });
}

export function useAdminPayments() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: adminBillingKeys.payments, queryFn: () => apiRequest<PaymentTransaction[]>('admin/billing/payments') });
}

export function useAdminAuditEvents() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: adminBillingKeys.audit, queryFn: () => apiRequest<BillingAuditEvent[]>('admin/billing/audit-events') });
}

export function useAdminRenewalStatus() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: adminBillingKeys.renewals, queryFn: () => apiRequest<RenewalStatus>('admin/billing/renewals') });
}

function useInvalidateAdminBilling() {
  const client = useQueryClient();
  return () => Promise.all([
    client.invalidateQueries({ queryKey: adminBillingKeys.plans }),
    client.invalidateQueries({ queryKey: adminBillingKeys.subscriptions }),
    client.invalidateQueries({ queryKey: adminBillingKeys.invoices }),
    client.invalidateQueries({ queryKey: adminBillingKeys.payments }),
    client.invalidateQueries({ queryKey: adminBillingKeys.audit }),
    client.invalidateQueries({ queryKey: adminBillingKeys.renewals }),
  ]);
}

export function useCreateAdminPlan() {
  const { apiRequest } = useAuth();
  const invalidate = useInvalidateAdminBilling();
  return useMutation({
    mutationFn: (values: PlanWrite) => apiRequest<SubscriptionPlan>('admin/billing/plans', { method: 'POST', body: JSON.stringify(values) }),
    onSuccess: invalidate,
  });
}

export function usePatchAdminPlan() {
  const { apiRequest } = useAuth();
  const invalidate = useInvalidateAdminBilling();
  return useMutation({
    mutationFn: ({ id, values }: { id: string; values: Partial<PlanWrite> }) => apiRequest<SubscriptionPlan>(`admin/billing/plans/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(values) }),
    onSuccess: invalidate,
  });
}

export function useAdminRefund() {
  const { apiRequest } = useAuth();
  const invalidate = useInvalidateAdminBilling();
  return useMutation({
    mutationFn: ({ transactionId, amount, reason, idempotencyKey }: { transactionId: string; amount: string; reason: string; idempotencyKey: string }) => apiRequest<PaymentTransaction>(`admin/billing/payments/${encodeURIComponent(transactionId)}/refund`, {
      method: 'POST', body: JSON.stringify({ amount, reason }), headers: { 'Idempotency-Key': idempotencyKey },
    }),
    onSuccess: invalidate,
  });
}
