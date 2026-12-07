export interface NotificationItem {
  id: string;
  category: string;
  event_type: string;
  title: string;
  message: string;
  related_entity_type: string | null;
  related_entity_id: string | null;
  read_at: string | null;
  created_at: string;
}

export interface NotificationList { items: NotificationItem[]; total: number; limit: number; offset: number }
export interface NotificationPreferences {
  in_app_enabled: boolean; email_enabled: boolean; booking_updates: boolean;
  assignment_updates: boolean; billing_updates: boolean; reminders: boolean; updated_at: string;
}
