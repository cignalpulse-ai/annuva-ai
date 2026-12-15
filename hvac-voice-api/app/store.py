from datetime import datetime, timezone
from uuid import uuid4
from app.models import Advisor, CallRecord, ReceptionistConfig, SessionMessage

ADVISORS: list[Advisor] = [
    Advisor(
        id="adv_1",
        name="Chidinma Okafor",
        role="Senior Property Advisor (Lekki Developments)",
        email="josepholaitan18@gmail.com",
        specialty="Property Viewing",
        available=True,
    ),
    Advisor(
        id="adv_2",
        name="Tunde Adeyemi",
        role="Diaspora Investment Specialist",
        email="josepholaitan18@gmail.com",
        specialty="Diaspora Buyer",
        available=True,
    ),
    Advisor(
        id="adv_3",
        name="Amina Bello",
        role="Mortgage & Commercial Sales Lead",
        email="josepholaitan18@gmail.com",
        specialty="Mortgage & Pricing",
        available=True,
    ),
    Advisor(
        id="adv_4",
        name="Emeka Nwosu",
        role="Facilities & HVAC Maintenance Coordinator",
        email="josepholaitan18@gmail.com",
        specialty="Facility & HVAC Support",
        available=True,
    ),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def next_call_id() -> str:
    return f"sess_{uuid4().hex[:6]}"


def next_msg_id() -> str:
    return f"msg_{uuid4().hex[:8]}"


CALLS: list[CallRecord] = [
    CallRecord(
        id="sess_101",
        caller_name="Tolu Adebayo",
        caller_phone="+447700900412",
        service_address="Manchester, UK (Diaspora)",
        issue_summary="Interested in Platinum Terraces Ikate and remote diaspora purchase steps.",
        category="Diaspora Buyer",
        urgency="urgent",
        status="new",
        handler="ai",
        transcript=(
            "Receptionist: Welcome to Annuva Homes. How may I assist you with your property goals today?\n\n"
            "Caller (Tolu Adebayo): Hi, I'm based in Manchester and looking at Platinum Terraces in Ikate.\n\n"
            "Receptionist: Platinum Terraces in Ikate is one of our signature residential developments. Would you like an overview of the remote diaspora documentation process or to connect with an advisor?"
        ),
        created_at="2026-12-08T10:15:00Z",
        messages=[
            SessionMessage(
                id="msg_1",
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content="Welcome to Annuva Homes. How may I assist you with your property goals today?",
                timestamp="2026-12-08T10:15:00Z",
            ),
            SessionMessage(
                id="msg_2",
                sender_type="customer",
                sender_name="Tolu Adebayo",
                content="Hi, I'm based in Manchester and looking at Platinum Terraces in Ikate.",
                timestamp="2026-12-08T10:15:20Z",
            ),
            SessionMessage(
                id="msg_3",
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content="Platinum Terraces in Ikate is one of our signature residential developments. Would you like an overview of the remote diaspora documentation process or to connect with an advisor?",
                timestamp="2026-12-08T10:15:35Z",
            ),
        ],
    ),
    CallRecord(
        id="sess_102",
        caller_name="Bisola Ogunleye",
        caller_phone="+2348039589703",
        service_address="KAZ Apartments, Eleganza, Lekki",
        issue_summary="Central AC unit in Apartment 4B not cooling properly.",
        category="Facility & HVAC Support",
        urgency="emergency",
        status="new",
        handler="ai",
        transcript=(
            "Receptionist: Welcome to Annuva Homes. How may I assist you today?\n\n"
            "Caller (Bisola Ogunleye): Our AC unit at KAZ Apartments Eleganza stopped cooling this afternoon.\n\n"
            "Receptionist: I've logged this as a priority facility request for KAZ Apartments. Would you like me to connect you directly with our facilities coordinator?"
        ),
        created_at="2026-12-08T11:05:00Z",
        messages=[
            SessionMessage(
                id="msg_4",
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content="Welcome to Annuva Homes. How may I assist you today?",
                timestamp="2026-12-08T11:05:00Z",
            ),
            SessionMessage(
                id="msg_5",
                sender_type="customer",
                sender_name="Bisola Ogunleye",
                content="Our AC unit at KAZ Apartments Eleganza stopped cooling this afternoon.",
                timestamp="2026-12-08T11:05:18Z",
            ),
            SessionMessage(
                id="msg_6",
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content="I've logged this as a priority facility request for KAZ Apartments. Would you like me to connect you directly with our facilities coordinator?",
                timestamp="2026-12-08T11:05:30Z",
            ),
        ],
    ),
]

CONFIG = ReceptionistConfig(
    company_name="Annuva Homes Limited",
    greeting_message=(
        "Welcome to Annuva Homes — Own Premium Property in Lekki from anywhere in the world. "
        "How may I assist you today?"
    ),
    business_hours="Mon–Fri: 9:00 AM – 5:00 PM (WAT)",
    emergency_on_call_phone="+2349030008910",
    service_areas=[
        "Orchid Road, Lekki",
        "Eleganza, Lekki",
        "Ikate, Lekki",
        "Chevron Drive",
        "Iberekodo",
        "Lafiaji",
    ],
    human_timeout_minutes=5,
)