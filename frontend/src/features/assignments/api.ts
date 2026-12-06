import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../auth/AuthContext';
import type { AdminAssignment, CandidateEvaluation, MatchingQueueItem, PassengerAssignmentSummary, TargetType } from './types';

export const assignmentKeys = {
  passengerList: ['passenger-assignments', 'list'] as const,
  passengerTarget: (type: TargetType, id: string) => ['passenger-assignments', type, id] as const,
  adminQueue: ['admin-matching', 'queue'] as const,
  adminCandidates: (type: TargetType, id: string) => ['admin-matching', 'candidates', type, id] as const,
  adminAssignments: ['admin-matching', 'assignments'] as const,
};

export function usePassengerAssignments() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: assignmentKeys.passengerList, queryFn: () => apiRequest<PassengerAssignmentSummary[]>('passengers/me/assignments?limit=100') });
}
export function usePassengerAssignment(type: TargetType, id: string) {
  const { apiRequest } = useAuth();
  const path = type === 'booking' ? `bookings/${encodeURIComponent(id)}/assignments` : `ride-occurrences/${encodeURIComponent(id)}/assignments`;
  return useQuery({ queryKey: assignmentKeys.passengerTarget(type, id), queryFn: () => apiRequest<PassengerAssignmentSummary>(path), enabled: Boolean(id) });
}
export function useMatchingQueue() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: assignmentKeys.adminQueue, queryFn: () => apiRequest<MatchingQueueItem[]>('admin/matching-queue?limit=100') });
}
export function useAdminAssignments() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: assignmentKeys.adminAssignments, queryFn: () => apiRequest<AdminAssignment[]>('admin/assignments') });
}
export function useCandidateResults(type: TargetType, id: string) {
  const { apiRequest } = useAuth();
  const resource = type === 'booking' ? 'bookings' : 'ride-occurrences';
  return useQuery({ queryKey: assignmentKeys.adminCandidates(type, id), queryFn: () => apiRequest<CandidateEvaluation[]>(`admin/${resource}/${encodeURIComponent(id)}/candidate-results`), enabled: Boolean(id) });
}
export function useManualAssignment(type: TargetType, id: string) {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  const resource = type === 'booking' ? 'bookings' : 'ride-occurrences';
  return useMutation({
    mutationFn: (body: { driver_profile_id: string; vehicle_id: string; reason: string }) => apiRequest<AdminAssignment>(`admin/${resource}/${encodeURIComponent(id)}/assign`, { method: 'POST', body: JSON.stringify(body) }),
    onSuccess: async () => { await Promise.all([client.invalidateQueries({ queryKey: assignmentKeys.adminQueue }), client.invalidateQueries({ queryKey: assignmentKeys.adminAssignments }), client.invalidateQueries({ queryKey: assignmentKeys.adminCandidates(type, id) })]); },
  });
}
export function useReassign() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, driver_profile_id, vehicle_id, reason }: { id: string; driver_profile_id: string; vehicle_id: string; reason: string }) => apiRequest<AdminAssignment>(`admin/assignments/${encodeURIComponent(id)}/reassign`, { method: 'POST', body: JSON.stringify({ driver_profile_id, vehicle_id, reason }) }),
    onSuccess: async () => { await Promise.all([client.invalidateQueries({ queryKey: assignmentKeys.adminQueue }), client.invalidateQueries({ queryKey: assignmentKeys.adminAssignments })]); },
  });
}
