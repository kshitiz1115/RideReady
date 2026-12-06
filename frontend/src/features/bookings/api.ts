import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../auth/AuthContext';
import type { Booking, BookingWrite, RecurringBooking, RecurringBookingWrite, RideOccurrence } from './types';

export const bookingKeys = {
  upcoming: ['bookings', 'upcoming'] as const,
  history: ['bookings', 'history'] as const,
  all: ['bookings', 'all'] as const,
  detail: (id: string) => ['bookings', 'detail', id] as const,
  recurring: ['recurring-bookings'] as const,
  occurrences: (id: string) => ['recurring-bookings', id, 'occurrences'] as const,
};

export function useUpcomingBookings(enabled = true) {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: bookingKeys.upcoming, queryFn: () => apiRequest<Booking[]>('bookings/upcoming'), enabled });
}

export function useBookingHistory(enabled = true) {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: bookingKeys.history, queryFn: () => apiRequest<Booking[]>('bookings/history'), enabled });
}

export function useRecurringBookings(enabled = true) {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: bookingKeys.recurring, queryFn: () => apiRequest<RecurringBooking[]>('recurring-bookings'), enabled });
}

export function useBooking(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: bookingKeys.detail(id), queryFn: () => apiRequest<Booking>(`bookings/${id}`), enabled: Boolean(id) });
}

export function useOccurrences(id: string) {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: bookingKeys.occurrences(id), queryFn: () => apiRequest<RideOccurrence[]>(`recurring-bookings/${id}/occurrences`), enabled: Boolean(id) });
}

export function useCreateBooking() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (data: BookingWrite) => apiRequest<Booking>('bookings', { method: 'POST', body: JSON.stringify(data) }),
    onSuccess: async () => { await Promise.all([
      client.invalidateQueries({ queryKey: bookingKeys.upcoming }),
      client.invalidateQueries({ queryKey: bookingKeys.all }),
    ]); },
  });
}

export function useCreateRecurringBooking() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (data: RecurringBookingWrite) => apiRequest<RecurringBooking>('recurring-bookings', { method: 'POST', body: JSON.stringify(data) }),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: bookingKeys.recurring }); },
  });
}

export function useBookingAction() {
  const { apiRequest } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, reason }: { path: string; reason?: string }) => apiRequest<Booking | RecurringBooking | RideOccurrence>(path, {
      method: 'POST', ...(reason ? { body: JSON.stringify({ reason }) } : {}),
    }),
    onSuccess: async () => { await Promise.all([
      client.invalidateQueries({ queryKey: ['bookings'] }),
      client.invalidateQueries({ queryKey: ['recurring-bookings'] }),
    ]); },
  });
}
