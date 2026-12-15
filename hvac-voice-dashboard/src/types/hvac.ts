export type UrgencyLevel = "emergency" | "urgent" | "routine";
export type CallStatus = "new" | "dispatched" | "resolved";
export type InquiryCategory =
  | "Property Viewing"
  | "Diaspora Buyer"
  | "Mortgage & Pricing"
  | "Land & Commercial"
  | "Facility & HVAC Support"
  | "General";

export type SessionHandler = "ai" | "human";

export interface Advisor {
  id: string;
  name: string;
  role: string;
  email: string;
  specialty: InquiryCategory;
  available: boolean;
}

export interface SessionMessage {
  id: string;
  sender_type: "customer" | "ai" | "human" | "system";
  sender_name: string;
  content: string;
  timestamp: string;
  image_url?: string | null;
}

export interface CallRecord {
  id: string;
  caller_name: string;
  caller_phone: string;
  service_address: string;
  issue_summary: string;
  category: InquiryCategory;
  urgency: UrgencyLevel;
  status: CallStatus;
  transcript: string;
  created_at: string;
  handler: SessionHandler;
  assigned_advisor?: Advisor | null;
  handoff_started_at?: string | null;
  last_human_activity_at?: string | null;
  messages: SessionMessage[];
}

export interface ReceptionistConfig {
  company_name: string;
  greeting_message: string;
  business_hours: string;
  emergency_on_call_phone: string;
  service_areas: string[];
  human_timeout_minutes?: number;
}