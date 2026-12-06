export type AssignmentStatus = 'offered' | 'accepted' | 'rejected' | 'expired' | 'cancelled' | 'completed' | 'reassignment_required';
export type TrackingStatus = 'unassigned' | 'offered' | 'assigned' | 'cancelled' | 'no_match';
export type TargetType = 'booking' | 'occurrence';

export interface PublicCoordinates { latitude: number; longitude: number }
export interface StatusEvent {
  id: string;
  previous_status: AssignmentStatus | null;
  status: AssignmentStatus;
  created_at: string;
  actor_user_id?: string | null;
  reason?: string | null;
}
export interface PublicDriver { driver_profile_id: string; display_name: string; years_experience: number | null }
export interface PublicVehicle {
  vehicle_id: string;
  make: string;
  model: string;
  model_year: number | null;
  colour: string | null;
  registration_number: string;
  registration_region: string;
  seating_capacity: number;
  wheelchair_accessible: boolean;
  wheelchair_spaces: number;
  capabilities: string[];
}
export interface PassengerAssignmentDetail {
  id: string;
  booking_id: string | null;
  ride_occurrence_id: string | null;
  status: AssignmentStatus;
  scheduled_at: string;
  ends_at: string;
  timezone_name: string;
  pickup_label: string;
  pickup: PublicCoordinates;
  dropoff_label: string;
  dropoff: PublicCoordinates;
  passenger_count: number;
  driver: PublicDriver | null;
  vehicle: PublicVehicle | null;
  offer_expires_at: string | null;
  created_at: string;
  updated_at: string;
  status_history: StatusEvent[];
}
export interface PassengerAssignmentSummary {
  status: AssignmentStatus | null;
  scheduled_at: string;
  booking_id: string | null;
  ride_occurrence_id: string | null;
  timezone_name: string;
  ride_status: string | null;
  tracking_status: TrackingStatus;
  message: string;
  current_assignment: PassengerAssignmentDetail | null;
  history: PassengerAssignmentDetail[];
}
export interface MatchingQueueItem {
  target_type: TargetType;
  target_id: string;
  booking_id: string | null;
  ride_occurrence_id: string | null;
  ride_status: string;
  scheduled_at: string;
  timezone_name: string;
  pickup_label: string;
  dropoff_label: string;
  passenger_count: number;
  assignment_status: AssignmentStatus | null;
  eligible_candidate_count: number;
  matching_outcome: 'eligible_candidates_available' | 'no_eligible_candidates';
}
export interface CandidateEvaluation {
  driver_profile_id: string;
  driver_display_name: string;
  vehicle_id: string | null;
  eligible: boolean;
  exclusion_reasons: string[];
  distance_meters: number | null;
  score: number | null;
  breakdown: Record<string, unknown>;
}
export interface AdminAssignment {
  id: string;
  booking_id: string | null;
  ride_occurrence_id: string | null;
  driver_profile_id: string;
  vehicle_id: string;
  status: AssignmentStatus;
  starts_at: string;
  ends_at: string;
  offer_expires_at: string | null;
  responded_at: string | null;
  rejection_reason: string | null;
  cancellation_reason: string | null;
  score: number | null;
  ranking_breakdown: Record<string, unknown>;
  created_by_user_id: string | null;
  accepted_by_user_id: string | null;
  created_at: string;
  updated_at: string;
  status_history: StatusEvent[];
}
