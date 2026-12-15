from typing import Literal
from pydantic import BaseModel, Field

UrgencyLevel = Literal["emergency", "urgent", "routine"]
CallStatus = Literal["new", "dispatched", "resolved"]
InquiryCategory = Literal[
    "Property Viewing",
    "Diaspora Buyer",
    "Mortgage & Pricing",
    "Land & Commercial",
    "Facility & HVAC Support",
    "General",
]
SessionHandler = Literal["ai", "human"]


class Advisor(BaseModel):
    id: str
    name: str
    role: str
    email: str
    specialty: InquiryCategory
    available: bool = True


class SessionMessage(BaseModel):
    id: str
    sender_type: Literal["customer", "ai", "human", "system"]
    sender_name: str
    content: str
    timestamp: str
    image_url: str | None = None


class CallRecord(BaseModel):
    id: str
    caller_name: str
    caller_phone: str
    service_address: str
    issue_summary: str
    category: InquiryCategory
    urgency: UrgencyLevel
    status: CallStatus = "new"
    transcript: str
    created_at: str
    # Temporary chat & human email handoff state
    handler: SessionHandler = "ai"
    assigned_advisor: Advisor | None = None
    handoff_started_at: str | None = None
    last_human_activity_at: str | None = None
    messages: list[SessionMessage] = Field(default_factory=list)


class CallStatusUpdate(BaseModel):
    status: CallStatus


class InboundCallInput(BaseModel):
    caller_name: str = Field(..., min_length=1)
    caller_phone: str = Field(..., min_length=3)
    service_address: str = Field(..., min_length=1)
    issue_summary: str = Field(..., min_length=1)
    category: InquiryCategory | None = None
    urgency: UrgencyLevel | None = None
    transcript: str | None = None


class ReceptionistConfig(BaseModel):
    company_name: str
    greeting_message: str
    business_hours: str
    emergency_on_call_phone: str
    service_areas: list[str]
    human_timeout_minutes: int = 5


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1)


class ReceptionistChatRequest(BaseModel):
    call_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    history: list[ChatMessage] = Field(default_factory=list)


class ReceptionistChatResponse(BaseModel):
    reply: str
    call: CallRecord


class AdvisorEmailReplyInput(BaseModel):
    call_id: str = Field(..., min_length=1)
    advisor_email: str | None = None
    raw_email_body: str = Field(..., min_length=1)