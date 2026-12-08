export type UserRole = 'passenger' | 'driver' | 'caregiver' | 'admin';

export interface AuthUser {
  id: string;
  full_name: string;
  email: string;
  phone_number: string | null;
  status: string;
  roles: UserRole[];
  passenger_profile?: {
    id: string;
    assistance_preference: string;
    assistance_instructions: string | null;
    interface_mode?: 'standard' | 'senior' | 'child';
    accessibility_requirements: Array<{ need: string; notes: string | null }>;
  } | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}
