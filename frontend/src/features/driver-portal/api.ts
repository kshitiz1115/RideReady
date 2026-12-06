import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../auth/AuthContext';
import type { DriverAssignment, DriverProfile, DriverVehicle } from './types';

export const driverPortalKeys = {
  profile: ['driver-portal', 'profile'] as const,
  vehicles: ['driver-portal', 'vehicles'] as const,
  offers: ['driver-portal', 'offers'] as const,
  assignments: ['driver-portal', 'assignments'] as const,
  assignment: (id: string) => ['driver-portal', 'assignment', id] as const,
};

export function useDriverProfile() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: driverPortalKeys.profile, queryFn: () => apiRequest<DriverProfile>('drivers/me') });
}

export function useDriverVehicles() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: driverPortalKeys.vehicles, queryFn: () => apiRequest<DriverVehicle[]>('drivers/me/vehicles') });
}

export function useDriverOffers() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: driverPortalKeys.offers, queryFn: () => apiRequest<DriverAssignment[]>('drivers/me/assignment-offers') });
}

export function useDriverAssignments() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: driverPortalKeys.assignments, queryFn: () => apiRequest<DriverAssignment[]>('drivers/me/assignments') });
}

export function useSetDriverAvailability() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (is_available: boolean) => apiRequest<DriverProfile>('drivers/me/availability', {
      method: 'PATCH', body: JSON.stringify({ is_available, unavailable_until: null }),
    }),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: driverPortalKeys.profile }); },
  });
}

export function useRespondToOffer() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action, reason }: { id: string; action: 'accept' | 'reject'; reason?: string }) =>
      apiRequest<DriverAssignment>(`drivers/me/assignments/${id}/${action}`, {
        method: 'POST', ...(reason ? { body: JSON.stringify({ reason }) } : {}),
      }),
    onSuccess: async () => { await Promise.all([
      client.invalidateQueries({ queryKey: driverPortalKeys.offers }),
      client.invalidateQueries({ queryKey: driverPortalKeys.assignments }),
    ]); },
  });
}

