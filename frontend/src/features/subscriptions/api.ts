import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../auth/AuthContext';
import type {
  FamilyMember,
  Invoice,
  PaymentTransaction,
  Subscription,
  SubscriptionPlan,
  UsageSummary,
} from './types';

export const subscriptionKeys = {
  all: ['subscriptions'] as const,
  plans: ['subscriptions', 'plans'] as const,
  mine: ['subscriptions', 'mine'] as const,
  detail: (id: string) => ['subscriptions', 'detail', id] as const,
  usage: (id: string) => ['subscriptions', 'usage', id] as const,
  invoices: (id: string) => ['subscriptions', 'invoices', id] as const,
  payments: (id: string) => ['subscriptions', 'payments', id] as const,
  family: (id: string) => ['subscriptions', 'family', id] as const,
};

export function useSubscriptionPlans() {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: subscriptionKeys.plans,
    queryFn: () => apiRequest<SubscriptionPlan[]>('billing/plans'),
  });
}

export function useMySubscriptions() {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: subscriptionKeys.mine,
    queryFn: () => apiRequest<Subscription[]>('subscriptions/me'),
  });
}

export function useSubscription(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: subscriptionKeys.detail(id),
    queryFn: () => apiRequest<Subscription>(`subscriptions/${encodeURIComponent(id)}`),
    enabled: Boolean(id),
  });
}

export function useSubscriptionUsage(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: subscriptionKeys.usage(id),
    queryFn: () => apiRequest<UsageSummary>(`subscriptions/${encodeURIComponent(id)}/usage`),
    enabled: Boolean(id),
  });
}

export function useSubscriptionInvoices(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: subscriptionKeys.invoices(id),
    queryFn: () => apiRequest<Invoice[]>(`subscriptions/${encodeURIComponent(id)}/invoices`),
    enabled: Boolean(id),
  });
}

export function useSubscriptionPayments(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: subscriptionKeys.payments(id),
    queryFn: () => apiRequest<PaymentTransaction[]>(`subscriptions/${encodeURIComponent(id)}/payments`),
    enabled: Boolean(id),
  });
}

export function useFamilyMembers(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: subscriptionKeys.family(id),
    queryFn: () => apiRequest<FamilyMember[]>(`subscriptions/${encodeURIComponent(id)}/family`),
    enabled: Boolean(id),
  });
}

function invalidateSubscriptionData(client: ReturnType<typeof useQueryClient>, id?: string) {
  const invalidations = [
    client.invalidateQueries({ queryKey: subscriptionKeys.mine }),
    ...(id
      ? [
          client.invalidateQueries({ queryKey: subscriptionKeys.detail(id) }),
          client.invalidateQueries({ queryKey: subscriptionKeys.usage(id) }),
          client.invalidateQueries({ queryKey: subscriptionKeys.invoices(id) }),
          client.invalidateQueries({ queryKey: subscriptionKeys.payments(id) }),
          client.invalidateQueries({ queryKey: subscriptionKeys.family(id) }),
        ]
      : []),
  ];
  return Promise.all(invalidations);
}

export function useCreateSubscription() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (planId: string) =>
      apiRequest<Subscription>('subscriptions', {
        method: 'POST',
        body: JSON.stringify({ plan_id: planId }),
      }),
    onSuccess: async (subscription) => {
      await invalidateSubscriptionData(client, subscription.id);
    },
  });
}

export function usePayInvoice() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ invoiceId, key }: { invoiceId: string; key: string; subscriptionId: string }) =>
      apiRequest<PaymentTransaction>(`billing/invoices/${encodeURIComponent(invoiceId)}/payments`, {
        method: 'POST',
        headers: { 'Idempotency-Key': key },
      }),
    onSuccess: async (_payment, variables) => {
      await invalidateSubscriptionData(client, variables.subscriptionId);
    },
  });
}

function useSubscriptionAction<TVariables>(action: (apiRequest: ReturnType<typeof useAuth>['apiRequest'], variables: TVariables) => Promise<Subscription>) {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (variables: TVariables) => action(apiRequest, variables),
    onSuccess: async (subscription) => invalidateSubscriptionData(client, subscription.id),
  });
}

export function usePauseSubscription() {
  return useSubscriptionAction<{ id: string }>((apiRequest, { id }) =>
    apiRequest<Subscription>(`subscriptions/${encodeURIComponent(id)}/pause`, { method: 'POST' }));
}

export function useResumeSubscription() {
  return useSubscriptionAction<{ id: string }>((apiRequest, { id }) =>
    apiRequest<Subscription>(`subscriptions/${encodeURIComponent(id)}/resume`, { method: 'POST' }));
}

export function useCancelSubscription() {
  return useSubscriptionAction<{ id: string; cancelAtPeriodEnd: boolean; reason: string }>(
    (apiRequest, { id, cancelAtPeriodEnd, reason }) =>
      apiRequest<Subscription>(`subscriptions/${encodeURIComponent(id)}/cancel`, {
        method: 'POST',
        body: JSON.stringify({ cancel_at_period_end: cancelAtPeriodEnd, reason }),
      }),
  );
}

export function useChangeSubscriptionPlan() {
  return useSubscriptionAction<{ id: string; planId: string }>((apiRequest, { id, planId }) =>
    apiRequest<Subscription>(`subscriptions/${encodeURIComponent(id)}/plan`, {
      method: 'POST',
      body: JSON.stringify({ plan_id: planId }),
    }));
}

export function useAddFamilyMember() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, dependentUserId }: { id: string; dependentUserId: string }) =>
      apiRequest<FamilyMember>(`subscriptions/${encodeURIComponent(id)}/family`, {
        method: 'POST',
        body: JSON.stringify({ dependent_user_id: dependentUserId }),
      }),
    onSuccess: async (_member, variables) => invalidateSubscriptionData(client, variables.id),
  });
}

export function useRemoveFamilyMember() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, userId }: { id: string; userId: string }) =>
      apiRequest<void>(`subscriptions/${encodeURIComponent(id)}/family/${encodeURIComponent(userId)}`, {
        method: 'DELETE',
      }),
    onSuccess: async (_result, variables) => invalidateSubscriptionData(client, variables.id),
  });
}
