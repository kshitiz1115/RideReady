export type EmergencyStatus = 'active' | 'acknowledged' | 'resolved' | 'false_alarm';
export type EmergencyRideType = 'booking' | 'occurrence';

export interface EmergencyStatusEvent {
  previous_status: EmergencyStatus | null;
  status: EmergencyStatus;
  actor_user_id: string | null;
  reason: string | null;
  created_at: string;
}

export interface EmergencyIncident {
  id: string;
  incident_reference: string;
  status: EmergencyStatus;
  incident_type: string;
  description: string | null;
  ride_type: EmergencyRideType | null;
  ride_id: string | null;
  driver_profile_id: string | null;
  latitude: number | null;
  longitude: number | null;
  occurred_at: string;
  created_at: string;
  updated_at: string;
  status_history: EmergencyStatusEvent[];
}

export interface EmergencyIncidentList {
  items: EmergencyIncident[];
  total: number;
  limit: number;
  offset: number;
}
