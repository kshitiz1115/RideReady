export interface Coordinates {
  latitude: number;
  longitude: number;
}

export interface BookingWrite {
  pickup_label: string;
  pickup: Coordinates;
  dropoff_label: string;
  dropoff: Coordinates;
  scheduled_at: string;
  passenger_count: number;
  accessibility_requirements: Array<Record<string, string | boolean>>;
  special_assistance_instructions: string | null;
  notes: string | null;
}

export interface Booking {
  id: string;
  status: 'requested' | 'confirmed' | 'cancelled' | 'completed' | 'no_show';
  scheduled_at: string;
  pickup_label: string;
  pickup: Coordinates;
  dropoff_label: string;
  dropoff: Coordinates;
  passenger_count: number;
  accessibility_requirements: Array<Record<string, string | boolean>>;
  special_assistance_instructions: string | null;
  notes: string | null;
  cancellation_reason: string | null;
  created_by_user_id?: string | null;
}

export type RecurrenceFrequency = 'daily' | 'weekly' | 'monthly' | 'custom';

export interface RecurringBookingWrite {
  frequency: RecurrenceFrequency;
  interval_count: number;
  weekdays: number[] | null;
  custom_rule: Record<string, string | number | number[]> | null;
  starts_on: string;
  ends_on: string | null;
  local_time: string;
  timezone_name: string;
  pickup_label: string;
  pickup: Coordinates;
  dropoff_label: string;
  dropoff: Coordinates;
  passenger_count: number;
  accessibility_requirements: Array<Record<string, string | boolean>>;
  special_assistance_instructions: string | null;
  cancellation_cutoff_minutes: number;
}

export interface RecurringBooking {
  id: string;
  frequency: RecurrenceFrequency;
  interval_count: number;
  weekdays: number[] | null;
  custom_rule: Record<string, string | number | number[]> | null;
  starts_on: string;
  ends_on: string | null;
  local_time: string;
  timezone_name: string;
  status: 'active' | 'paused' | 'cancelled' | 'completed';
  pickup_label: string;
  dropoff_label: string;
  passenger_count: number;
}

export interface RideOccurrence {
  id: string;
  scheduled_at: string;
  status: 'scheduled' | 'driver_en_route' | 'picked_up' | 'completed' | 'cancelled' | 'no_show';
  cancelled_at: string | null;
  cancellation_reason: string | null;
}
