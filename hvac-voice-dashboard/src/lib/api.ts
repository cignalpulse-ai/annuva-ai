import {
  CallRecord,
  CallStatus,
  ReceptionistConfig,
} from "@/types/hvac";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_PYTHON_API_URL || "http://localhost:8000";

export const MOCK_CALLS: CallRecord[] = [
  {
    id: "sess_101",
    caller_name: "Tolu Adebayo",
    caller_phone: "+447700900412",
    service_address: "Manchester, UK (Diaspora)",
    issue_summary:
      "Interested in Platinum Terraces Ikate and remote diaspora purchase steps.",
    category: "Diaspora Buyer",
    urgency: "urgent",
    status: "new",
    handler: "ai",
    transcript:
      "Receptionist: Welcome to Annuva Homes. How may I assist you with your property goals today?\n\nCaller (Tolu Adebayo): Hi, I'm based in Manchester and looking at Platinum Terraces in Ikate.\n\nReceptionist: Platinum Terraces in Ikate is one of our signature residential developments. Would you like an overview of the remote diaspora documentation process or to connect with an advisor?",
    created_at: "2026-12-08T10:15:00Z",
    messages: [
      {
        id: "msg_1",
        sender_type: "ai",
        sender_name: "Annuva AI Receptionist",
        content:
          "Welcome to Annuva Homes. How may I assist you with your property goals today?",
        timestamp: "2026-12-08T10:15:00Z",
      },
      {
        id: "msg_2",
        sender_type: "customer",
        sender_name: "Tolu Adebayo",
        content:
          "Hi, I'm based in Manchester and looking at Platinum Terraces in Ikate.",
        timestamp: "2026-12-08T10:15:20Z",
      },
      {
        id: "msg_3",
        sender_type: "ai",
        sender_name: "Annuva AI Receptionist",
        content:
          "Platinum Terraces in Ikate is one of our signature residential developments. Would you like an overview of the remote diaspora documentation process or to connect with an advisor?",
        timestamp: "2026-12-08T10:15:35Z",
      },
    ],
  },
  {
    id: "sess_102",
    caller_name: "Bisola Ogunleye",
    caller_phone: "+2348039589703",
    service_address: "KAZ Apartments, Eleganza, Lekki",
    issue_summary: "Central AC unit in Apartment 4B not cooling properly.",
    category: "Facility & HVAC Support",
    urgency: "emergency",
    status: "new",
    handler: "ai",
    transcript:
      "Receptionist: Welcome to Annuva Homes. How may I assist you today?\n\nCaller (Bisola Ogunleye): Our AC unit at KAZ Apartments Eleganza stopped cooling this afternoon.\n\nReceptionist: I've logged this as a priority facility request for KAZ Apartments. Would you like me to connect you directly with our facilities coordinator?",
    created_at: "2026-12-08T11:05:00Z",
    messages: [
      {
        id: "msg_4",
        sender_type: "ai",
        sender_name: "Annuva AI Receptionist",
        content: "Welcome to Annuva Homes. How may I assist you today?",
        timestamp: "2026-12-08T11:05:00Z",
      },
      {
        id: "msg_5",
        sender_type: "customer",
        sender_name: "Bisola Ogunleye",
        content:
          "Our AC unit at KAZ Apartments Eleganza stopped cooling this afternoon.",
        timestamp: "2026-12-08T11:05:18Z",
      },
      {
        id: "msg_6",
        sender_type: "ai",
        sender_name: "Annuva AI Receptionist",
        content:
          "I've logged this as a priority facility request for KAZ Apartments. Would you like me to connect you directly with our facilities coordinator?",
        timestamp: "2026-12-08T11:05:30Z",
      },
    ],
  },
];

export const DEFAULT_CONFIG: ReceptionistConfig = {
  company_name: "Annuva Homes Limited",
  greeting_message:
    "Welcome to Annuva Homes — Own Premium Property in Lekki from anywhere in the world. How may I assist you today?",
  business_hours: "Mon–Fri: 9:00 AM – 5:00 PM (WAT)",
  emergency_on_call_phone: "+2349030008910",
  service_areas: [
    "Orchid Road, Lekki",
    "Eleganza, Lekki",
    "Ikate, Lekki",
    "Chevron Drive",
    "Iberekodo",
    "Lafiaji",
  ],
  human_timeout_minutes: 5,
};

export interface SimulateCallPayload {
  caller_name: string;
  caller_phone: string;
  service_address: string;
  issue_summary: string;
  category?: CallRecord["category"];
  transcript?: string;
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

export async function fetchCallRecords(): Promise<{
  calls: CallRecord[];
  fromBackend: boolean;
}> {
  try {
    const res = await fetch(`${API_BASE_URL}/api/calls`, { cache: "no-store" });
    if (!res.ok) throw new Error("Failed to fetch sessions");
    const data = (await res.json()) as CallRecord[];
    return { calls: data, fromBackend: true };
  } catch {
    return { calls: MOCK_CALLS, fromBackend: false };
  }
}

export async function updateCallStatus(
  id: string,
  status: CallStatus
): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE_URL}/api/calls/${id}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function fetchReceptionistConfig(): Promise<ReceptionistConfig> {
  try {
    const res = await fetch(`${API_BASE_URL}/api/config`, { cache: "no-store" });
    if (!res.ok) throw new Error("Failed to fetch config");
    return (await res.json()) as ReceptionistConfig;
  } catch {
    return DEFAULT_CONFIG;
  }
}

export async function saveReceptionistConfig(
  config: ReceptionistConfig
): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE_URL}/api/config`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function simulateInboundCall(
  payload: SimulateCallPayload
): Promise<CallRecord> {
  const res = await fetch(`${API_BASE_URL}/api/voice/simulate-call`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error("Could not create temporary session on FastAPI backend");
  }
  return (await res.json()) as CallRecord;
}

export async function sendReceptionistMessage(
  callId: string,
  message: string,
  history: ChatTurn[]
): Promise<{ reply: string; call: CallRecord }> {
  const res = await fetch(`${API_BASE_URL}/api/voice/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      call_id: callId,
      message,
      history,
    }),
  });

  if (!res.ok) {
    let detail = "Failed to reach Annuva AI Receptionist";
    try {
      const json = await res.json();
      if (json?.detail) detail = String(json.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  return (await res.json()) as { reply: string; call: CallRecord };
}

export async function uploadSessionImage(
  callId: string,
  file: File,
  caption = ""
): Promise<{ reply: string; call: CallRecord }> {
  const formData = new FormData();
  formData.append("call_id", callId);
  formData.append("caption", caption);
  formData.append("file", file);

  const res = await fetch(`${API_BASE_URL}/api/voice/upload-image`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    let detail = "Image upload failed";
    try {
      const json = await res.json();
      if (json?.detail) detail = String(json.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  return (await res.json()) as { reply: string; call: CallRecord };
}

export async function simulateAdvisorEmailReply(
  callId: string,
  rawEmailBody: string,
  advisorEmail?: string
): Promise<CallRecord> {
  const res = await fetch(`${API_BASE_URL}/api/voice/email-reply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      call_id: callId,
      raw_email_body: rawEmailBody,
      advisor_email: advisorEmail,
    }),
  });
  if (!res.ok) {
    throw new Error("Failed to post advisor email reply");
  }
  return (await res.json()) as CallRecord;
}

export async function returnSessionToAi(callId: string): Promise<CallRecord> {
  const res = await fetch(`${API_BASE_URL}/api/voice/${callId}/return-to-ai`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error("Failed to hand session back to AI");
  }
  return (await res.json()) as CallRecord;
}