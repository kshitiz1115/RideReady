import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../auth/AuthContext';
import type { NotificationList, NotificationPreferences } from './types';

export const notificationKeys = {
  all: ['notifications'] as const,
  list: (unreadOnly = false, offset = 0) => ['notifications', 'list', unreadOnly, offset] as const,
  count: ['notifications', 'unread-count'] as const,
  preferences: ['notifications', 'preferences'] as const,
};

export function useNotifications(unreadOnly = false, enabled = true, offset = 0) {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: notificationKeys.list(unreadOnly, offset), queryFn: () => apiRequest<NotificationList>(`notifications?limit=50&offset=${offset}${unreadOnly ? '&unread_only=true' : ''}`), enabled });
}
export function useUnreadCount(enabled = true) {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: notificationKeys.count, queryFn: () => apiRequest<{ unread_count: number }>('notifications/unread-count'), enabled, refetchInterval: 60_000, refetchIntervalInBackground: false });
}
export function useNotificationPreferences() {
  const { apiRequest } = useAuth();
  return useQuery({ queryKey: notificationKeys.preferences, queryFn: () => apiRequest<NotificationPreferences>('notifications/preferences') });
}
export function useMarkNotificationRead() {
  const { apiRequest } = useAuth(); const client = useQueryClient();
  return useMutation({ mutationFn: (id: string) => apiRequest(`notifications/${encodeURIComponent(id)}/read`, { method: 'PATCH' }), onSuccess: async () => { await client.invalidateQueries({ queryKey: notificationKeys.all }); } });
}
export function useMarkAllNotificationsRead() {
  const { apiRequest } = useAuth(); const client = useQueryClient();
  return useMutation({ mutationFn: () => apiRequest('notifications/read-all', { method: 'PATCH' }), onSuccess: async () => { await client.invalidateQueries({ queryKey: notificationKeys.all }); } });
}
export function useUpdateNotificationPreferences() {
  const { apiRequest } = useAuth(); const client = useQueryClient();
  return useMutation({ mutationFn: (values: Partial<Omit<NotificationPreferences, 'updated_at'>>) => apiRequest<NotificationPreferences>('notifications/preferences', { method: 'PATCH', body: JSON.stringify(values) }), onSuccess: async (saved) => { client.setQueryData(notificationKeys.preferences, saved); await client.invalidateQueries({ queryKey: notificationKeys.preferences }); } });
}
