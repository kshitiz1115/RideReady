import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../auth/AuthContext';
import type { EmergencyIncident, EmergencyIncidentList, EmergencyRideType } from './types';

export const emergencyKeys = {
  incident: (id: string) => ['emergency', 'incident', id] as const,
  driverList: ['driver-emergency-incidents'] as const,
  adminList: (status: string, reference: string, offset: number) => ['admin-emergency-incidents', status, reference, offset] as const,
  adminDetail: (id: string) => ['admin-emergency-incident', id] as const,
};

export function useAdminEmergencyIncidents(status: string, reference: string, offset: number) {
  const { apiRequest } = useAuth();
  const params = new URLSearchParams({ limit: '30', offset: String(offset) });
  if (status !== 'all') params.set('status', status);
  if (reference) params.set('reference', reference);
  return useQuery({
    queryKey: emergencyKeys.adminList(status, reference, offset),
    queryFn: () => apiRequest<EmergencyIncidentList>(`admin/emergency/incidents?${params.toString()}`),
  });
}

export function useAdminEmergencyIncident(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: emergencyKeys.adminDetail(id),
    queryFn: () => apiRequest<EmergencyIncident>(`admin/emergency/incidents/${encodeURIComponent(id)}`),
    enabled: Boolean(id),
  });
}

export function useAdminEmergencyStatus() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status, reason }: { id: string; status: 'acknowledged' | 'resolved'; reason?: string }) =>
      apiRequest<EmergencyIncident>(`admin/emergency/incidents/${encodeURIComponent(id)}/status`, {
        method: 'PATCH', body: JSON.stringify({ status, ...(reason ? { reason } : {}) }),
      }),
    onSuccess: async (incident) => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ['admin-emergency-incidents'] }),
        client.setQueryData(emergencyKeys.adminDetail(incident.id), incident),
      ]);
    },
  });
}

export function useEmergencyIncident(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: emergencyKeys.incident(id),
    queryFn: () => apiRequest<EmergencyIncident>(`emergency/incidents/${encodeURIComponent(id)}`),
    enabled: Boolean(id),
  });
}

export function useActivateEmergency() {
  const { apiRequest } = useAuth();
  return useMutation({
    mutationFn: ({ rideType, rideId, description, idempotencyKey }: {
      rideType: EmergencyRideType; rideId: string; description: string; idempotencyKey: string;
    }) => apiRequest<EmergencyIncident>('emergency/incidents', {
      method: 'POST',
      headers: { 'Idempotency-Key': idempotencyKey },
      body: JSON.stringify({ ride_type: rideType, ride_id: rideId, incident_type: 'passenger assistance', ...(description ? { description } : {}) }),
    }),
  });
}

export function useDriverEmergencyIncidents() {
  const { apiRequest } = useAuth();
  return useQuery({
    queryKey: emergencyKeys.driverList,
    queryFn: () => apiRequest<EmergencyIncidentList>('drivers/me/emergency-incidents?limit=30&offset=0'),
  });
}

export function useAcknowledgeEmergency() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiRequest<EmergencyIncident>(`drivers/me/emergency-incidents/${encodeURIComponent(id)}/acknowledge`, { method: 'POST' }),
    onSuccess: async (incident) => {
      await Promise.all([
        client.invalidateQueries({ queryKey: emergencyKeys.driverList }),
        client.setQueryData(emergencyKeys.incident(incident.id), incident),
      ]);
    },
  });
}
