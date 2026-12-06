export interface DriverSchedule {
  id?: string;
  weekday: number;
  start_time: string;
  end_time: string;
}

export interface DriverProfile {
  id: string;
  user_id: string;
  legal_name: string | null;
  verification_status: string;
  background_status: string;
  review_feedback: string | null;
  is_available: boolean;
  unavailable_until: string | null;
  availability_schedules: DriverSchedule[];
}

export interface DriverVehicle {
  id: string;
  registration_number: string;
  registration_region: string;
  make: string;
  model: string;
  verification_status: string;
  wheelchair_accessible: boolean;
  capabilities: string[];
}

export interface DriverAssignment {
  id: string;
  booking_id: string | null;
  ride_occurrence_id: string | null;
  driver_profile_id: string;
  vehicle_id: string;
  status: 'offered' | 'accepted' | 'rejected' | 'expired' | 'cancelled' | 'completed' | 'reassignment_required';
  starts_at: string;
  ends_at: string;
  offer_expires_at: string | null;
  responded_at: string | null;
  rejection_reason: string | null;
  cancellation_reason: string | null;
  score: number | null;
  ranking_breakdown: Record<string, unknown>;
}

export const weekdayNames = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

